"""Deterministic dependency-aware replay and comparison benchmark.

The benchmark asks a narrow question: when call order changes but declared
effects prove the calls independent, does dependency-aware replay retain the
run while strict replay rejects it? It also checks the converse: when a
declared edge exists, dependency-aware replay must accept exactly the orders
that preserve that edge.
"""

from __future__ import annotations

import itertools
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Literal

from stepfork import ReplaySession, record, trace_tool
from stepfork.dependency import (
    ComparisonStatus,
    DependencyEdge,
    DependencyType,
    ToolEffect,
    TraceDependencyMetadata,
    compare_traces_dependency_aware,
    write_dependency_metadata,
)
from stepfork.diff import diff_traces
from stepfork.replay import ReplayError
from stepfork.replay.plan import extract_recorded_calls
from stepfork.trace import Trace

Outcome = Literal["passed", "rejected"]


@trace_tool(name="read_alpha")
def read_alpha() -> dict[str, str]:
    return {"value": "alpha"}


@trace_tool(name="read_beta")
def read_beta() -> dict[str, str]:
    return {"value": "beta"}


@trace_tool(name="read_gamma")
def read_gamma() -> dict[str, str]:
    return {"value": "gamma"}


@trace_tool(name="write_record")
def write_record() -> dict[str, bool]:
    return {"written": True}


@trace_tool(name="read_record")
def read_record() -> dict[str, str]:
    return {"value": "record"}


INDEPENDENT_TOOLS = {
    "read_alpha": read_alpha,
    "read_beta": read_beta,
    "read_gamma": read_gamma,
}
DEPENDENT_TOOLS = {
    "write_record": write_record,
    "read_record": read_record,
    "read_gamma": read_gamma,
}
INDEPENDENT_EFFECTS = {
    "read_alpha": ToolEffect(reads=("alpha",)),
    "read_beta": ToolEffect(reads=("beta",)),
    "read_gamma": ToolEffect(reads=("gamma",)),
}
DEPENDENT_EFFECTS = {
    "write_record": ToolEffect(writes=("record",), idempotent=True),
    "read_record": ToolEffect(reads=("record",)),
    "read_gamma": ToolEffect(reads=("gamma",)),
}


@dataclass(frozen=True)
class OrderResult:
    order: tuple[str, ...]
    strict_replay: Outcome
    dependency_replay: Outcome
    strict_diff_equivalent: bool
    dependency_diff_status: str
    dependency_diff_equivalent: bool


@dataclass(frozen=True)
class ScenarioResult:
    name: str
    baseline_order: tuple[str, ...]
    orders: tuple[OrderResult, ...]
    strict_replay_accepted: int
    dependency_replay_accepted: int
    strict_diff_equivalent: int
    dependency_diff_passed: int


def permutations(order: tuple[str, ...]) -> tuple[tuple[str, ...], ...]:
    return tuple(itertools.permutations(order))


def _record(path: Path, order: tuple[str, ...], tools: dict[str, object]) -> None:
    with record("dependency-aware-benchmark", output=path):
        for name in order:
            tools[name]()  # type: ignore[operator]


def _write_metadata(
    path: Path,
    effects: dict[str, ToolEffect],
    *,
    edge: tuple[str, str] | None = None,
) -> None:
    calls = extract_recorded_calls(Trace.load(path))
    by_label = {call.label: call for call in calls}
    dependencies = []
    if edge is not None:
        source, target = edge
        dependencies.append(
            DependencyEdge(
                source_call_id=by_label[source].call_event_id,
                target_call_id=by_label[target].call_event_id,
                dependency_type=DependencyType.DATA,
                resource="record",
            )
        )
    write_dependency_metadata(
        path,
        TraceDependencyMetadata(
            effects={call.call_event_id: effects[call.label] for call in calls},
            dependencies=dependencies,
        ),
    )


def _attempt_replay(
    path: Path,
    order: tuple[str, ...],
    tools: dict[str, object],
    *,
    comparison: str,
) -> Outcome:
    try:
        with ReplaySession.from_trace(path, comparison=comparison) as replay:  # type: ignore[arg-type]
            for name in order:
                tools[name]()  # type: ignore[operator]
            replay.verify_complete()
    except ReplayError:
        return "rejected"
    return "passed"


def _attempt_compare(
    baseline: Path,
    candidate: Path,
) -> tuple[str, bool]:
    result = compare_traces_dependency_aware(baseline, candidate)
    return result.status.value, result.equivalent


def evaluate_scenario(
    root: Path,
    *,
    name: str,
    baseline_order: tuple[str, ...],
    tools: dict[str, object],
    effects: dict[str, ToolEffect],
    edge: tuple[str, str] | None = None,
) -> ScenarioResult:
    baseline = root / f"{name}-baseline.sftrace"
    _record(baseline, baseline_order, tools)
    _write_metadata(baseline, effects, edge=edge)

    results: list[OrderResult] = []
    for index, order in enumerate(permutations(baseline_order)):
        candidate = root / f"{name}-candidate-{index}.sftrace"
        _record(candidate, order, tools)
        _write_metadata(candidate, effects, edge=edge)
        strict_replay = _attempt_replay(
            baseline, order, tools, comparison="strict"
        )
        dependency_replay = _attempt_replay(
            baseline, order, tools, comparison="dependency-aware"
        )
        strict_diff = diff_traces(baseline, candidate)
        dep_status, dep_equivalent = _attempt_compare(baseline, candidate)
        results.append(
            OrderResult(
                order=order,
                strict_replay=strict_replay,
                dependency_replay=dependency_replay,
                strict_diff_equivalent=strict_diff.equivalent,
                dependency_diff_status=dep_status,
                dependency_diff_equivalent=dep_equivalent,
            )
        )

    return ScenarioResult(
        name=name,
        baseline_order=baseline_order,
        orders=tuple(results),
        strict_replay_accepted=sum(
            item.strict_replay == "passed" for item in results
        ),
        dependency_replay_accepted=sum(
            item.dependency_replay == "passed" for item in results
        ),
        strict_diff_equivalent=sum(item.strict_diff_equivalent for item in results),
        dependency_diff_passed=sum(
            item.dependency_diff_status == ComparisonStatus.PASSED.value
            for item in results
        ),
    )


def evaluate(root: Path) -> dict[str, object]:
    root.mkdir(parents=True, exist_ok=True)
    independent = evaluate_scenario(
        root,
        name="independent",
        baseline_order=("read_alpha", "read_beta", "read_gamma"),
        tools=INDEPENDENT_TOOLS,
        effects=INDEPENDENT_EFFECTS,
    )
    dependent = evaluate_scenario(
        root,
        name="dependent",
        baseline_order=("write_record", "read_record", "read_gamma"),
        tools=DEPENDENT_TOOLS,
        effects=DEPENDENT_EFFECTS,
        edge=("write_record", "read_record"),
    )
    return {
        "benchmark": "dependency-aware-replay",
        "schema_version": "0.1",
        "scenarios": [asdict(independent), asdict(dependent)],
    }
