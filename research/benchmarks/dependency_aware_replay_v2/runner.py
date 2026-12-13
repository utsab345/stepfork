"""Run the V2 dependency-aware replay benchmark and save its separate results."""

from __future__ import annotations

import json
import time
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, Literal

from research.benchmarks.dependency_aware_replay_v2.fixtures import (
    FIXTURES,
    FixtureSpec,
    Order,
    Tool,
    send_notice,
    tamper_source,
    tamper_target,
)
from stepfork import ReplaySession, record
from stepfork.dependency import (
    ComparisonStatus,
    DependencyEdge,
    DependencyMetadataError,
    DependencyType,
    RetryInfo,
    ToolEffect,
    TraceDependencyMetadata,
    compare_traces_dependency_aware,
    write_dependency_metadata,
)
from stepfork.replay import ReplayError
from stepfork.replay.plan import extract_recorded_calls
from stepfork.trace import Trace

ReplayMode = Literal["strict", "dependency-aware"]
Outcome = Literal["passed", "rejected"]

NOTICE_EFFECT = ToolEffect(
    writes=("external:notice-outbox",),
    external_side_effect=True,
    idempotent=False,
    complete=True,
)
TAMPER_EFFECTS = {
    "tamper_source": ToolEffect(reads=("tamper:source",), read_only=True),
    "tamper_target": ToolEffect(reads=("tamper:target",), read_only=True),
}
TAMPER_EDGE = (
    "tamper_source",
    "tamper_target",
    DependencyType.DATA,
    "tamper:edge",
)


@dataclass(frozen=True)
class CaseResult:
    case_id: str
    order: Order
    expected_strict_replay_accept: bool
    strict_replay_accept: bool
    expected_dependency_replay_accept: bool
    dependency_replay_accept: bool
    expected_comparison_status: str
    comparison_status: str
    strict_runtime_ns: int
    dependency_runtime_ns: int


def _record(path: Path, order: Order, tools: Mapping[str, Tool]) -> None:
    with record("dependency-aware-replay-v2", output=path):
        for name in order:
            tools[name]()


def _write_metadata(path: Path, spec: FixtureSpec) -> None:
    if spec.effects is None:
        return
    calls = extract_recorded_calls(Trace.load(path))
    by_label = {call.label: call for call in calls}
    effects = {call.call_event_id: spec.effects[call.label] for call in calls}
    dependencies = [
        DependencyEdge(
            source_call_id=by_label[source].call_event_id,
            target_call_id=by_label[target].call_event_id,
            dependency_type=dependency_type,
            resource=resource,
        )
        for source, target, dependency_type, resource in spec.dependencies
    ]
    write_dependency_metadata(
        path,
        TraceDependencyMetadata(effects=effects, dependencies=dependencies),
    )


def _replay(
    path: Path,
    order: Order,
    tools: Mapping[str, Tool],
    mode: ReplayMode,
) -> tuple[bool, int, str | None]:
    start = time.perf_counter_ns()
    try:
        with ReplaySession.from_trace(path, comparison=mode) as replay:
            for name in order:
                tools[name]()
            replay.verify_complete()
    except (DependencyMetadataError, ReplayError) as exc:
        return False, time.perf_counter_ns() - start, str(exc)
    return True, time.perf_counter_ns() - start, None


def _compare(baseline: Path, candidate: Path) -> str:
    try:
        result = compare_traces_dependency_aware(baseline, candidate)
    except DependencyMetadataError:
        return "integrity_rejected"
    return result.status.value


def _evaluate_fixture(root: Path, spec: FixtureSpec) -> list[CaseResult]:
    baseline = root / f"{spec.key.lower()}-baseline.sftrace"
    _record(baseline, spec.baseline_order, spec.tools)
    _write_metadata(baseline, spec)

    cases: list[CaseResult] = []
    for index, order in enumerate(spec.all_orders):
        candidate = root / f"{spec.key.lower()}-candidate-{index}.sftrace"
        _record(candidate, order, spec.tools)
        _write_metadata(candidate, spec)

        strict_accept, strict_ns, _ = _replay(baseline, order, spec.tools, "strict")
        dependency_accept, dependency_ns, _ = _replay(
            baseline, order, spec.tools, "dependency-aware"
        )
        observed_status = _compare(baseline, candidate)
        expected_accept = order in spec.valid_orders
        expected_status = (
            ComparisonStatus.PASSED.value if expected_accept else spec.invalid_status
        )
        cases.append(
            CaseResult(
                case_id=f"{spec.key}:{index}",
                order=order,
                expected_strict_replay_accept=expected_accept,
                strict_replay_accept=strict_accept,
                expected_dependency_replay_accept=expected_accept,
                dependency_replay_accept=dependency_accept,
                expected_comparison_status=expected_status,
                comparison_status=observed_status,
                strict_runtime_ns=strict_ns,
                dependency_runtime_ns=dependency_ns,
            )
        )
    return cases


def _effect_sidecar(
    path: Path,
    *,
    effects: dict[str, ToolEffect],
    dependency: tuple[str, str, DependencyType, str | None] | None = None,
    retry_of_previous: bool = False,
) -> None:
    calls = extract_recorded_calls(Trace.load(path))
    by_label = {call.label: call for call in calls}
    edges = []
    if dependency is not None:
        source, target, dependency_type, resource = dependency
        edges.append(
            DependencyEdge(
                source_call_id=by_label[source].call_event_id,
                target_call_id=by_label[target].call_event_id,
                dependency_type=dependency_type,
                resource=resource,
            )
        )
    retries = {}
    if retry_of_previous:
        retries[calls[-1].call_event_id] = RetryInfo(
            retry_of=calls[-2].call_event_id,
            attempt=2,
            reason="benchmark duplicate attempt",
        )
    write_dependency_metadata(
        path,
        TraceDependencyMetadata(
            effects={call.call_event_id: effects[call.label] for call in calls},
            dependencies=edges,
            retries=retries,
        ),
    )


def _evaluate_duplicate(root: Path) -> tuple[list[CaseResult], dict[str, Any]]:
    name = "send_notice"
    tool: Mapping[str, Tool] = {name: send_notice}
    effect = NOTICE_EFFECT
    baseline = root / "g-baseline.sftrace"
    _record(baseline, (name,), tool)
    _effect_sidecar(baseline, effects={name: effect})

    results: list[CaseResult] = []
    duplicate_info: dict[str, Any] = {}
    for suffix, use_retry_metadata in (
        ("duplicate", False),
        ("retry", True),
    ):
        candidate = root / f"g-{suffix}.sftrace"
        _record(candidate, (name, name), tool)
        _effect_sidecar(
            candidate,
            effects={name: effect},
            retry_of_previous=use_retry_metadata,
        )
        comparison = compare_traces_dependency_aware(baseline, candidate)
        strict_accept, strict_ns, _ = _replay(baseline, (name, name), tool, "strict")
        dependency_accept, dependency_ns, _ = _replay(
            baseline, (name, name), tool, "dependency-aware"
        )
        comparison_detected = (
            bool(comparison.duplicate_calls)
            if not use_retry_metadata
            else any(not finding.allowed for finding in comparison.retry_findings)
        )
        results.append(
            CaseResult(
                case_id=f"G:{suffix}",
                order=(name, name),
                expected_strict_replay_accept=False,
                strict_replay_accept=strict_accept,
                expected_dependency_replay_accept=False,
                dependency_replay_accept=dependency_accept,
                expected_comparison_status=ComparisonStatus.FAILED.value,
                comparison_status=comparison.status.value,
                strict_runtime_ns=strict_ns,
                dependency_runtime_ns=dependency_ns,
            )
        )
        duplicate_info[f"{suffix}_comparison_detected"] = comparison_detected
        duplicate_info[f"{suffix}_comparison_status"] = comparison.status.value
    return results, {
        **duplicate_info,
        "strict_replay_error_on_duplicate": not strict_accept,
        "dependency_replay_error_on_duplicate": not dependency_accept,
        "non_idempotent_retry_rejected": (
            duplicate_info.get("retry_comparison_detected", False)
            and duplicate_info.get("retry_comparison_status")
            == ComparisonStatus.FAILED.value
        ),
    }


def _evaluate_tamper(root: Path) -> tuple[CaseResult, dict[str, Any]]:
    order = ("tamper_source", "tamper_target")
    tools = {
        "tamper_source": tamper_source,
        "tamper_target": tamper_target,
    }
    baseline = root / "i-tampered.sftrace"
    _record(baseline, order, tools)
    _effect_sidecar(baseline, effects=TAMPER_EFFECTS, dependency=TAMPER_EDGE)
    sidecar = baseline / "dependencies.json"
    metadata = json.loads(sidecar.read_text(encoding="utf-8"))
    metadata["dependencies"] = []
    sidecar.write_text(json.dumps(metadata), encoding="utf-8")

    strict_accept, strict_ns, strict_error = _replay(baseline, order, tools, "strict")
    dependency_accept, dependency_ns, dependency_error = _replay(
        baseline, order, tools, "dependency-aware"
    )
    comparison_status = _compare(baseline, baseline)
    case = CaseResult(
        case_id="I:removed-edge-tamper",
        order=order,
        expected_strict_replay_accept=True,
        strict_replay_accept=strict_accept,
        expected_dependency_replay_accept=False,
        dependency_replay_accept=dependency_accept,
        expected_comparison_status="integrity_rejected",
        comparison_status=comparison_status,
        strict_runtime_ns=strict_ns,
        dependency_runtime_ns=dependency_ns,
    )
    return case, {
        "tamper_comparison_detected": comparison_status == "integrity_rejected",
        "tamper_dependency_replay_detected": (
            not dependency_accept
            and dependency_error is not None
            and "integrity" in dependency_error.lower()
        ),
        "strict_replay_ignores_dependency_sidecar": (
            strict_accept and strict_error is None
        ),
    }


def _confusion(
    cases: list[CaseResult],
    mode: Literal["strict", "dependency", "comparison"],
) -> dict[str, Any]:
    if mode == "strict":
        expected = [case.expected_strict_replay_accept for case in cases]
        observed = [case.strict_replay_accept for case in cases]
    elif mode == "dependency":
        expected = [case.expected_dependency_replay_accept for case in cases]
        observed = [case.dependency_replay_accept for case in cases]
    else:
        expected = [
            status == ComparisonStatus.PASSED.value
            for status in (case.expected_comparison_status for case in cases)
        ]
        observed = [
            status == ComparisonStatus.PASSED.value
            for status in (case.comparison_status for case in cases)
        ]

    tp = sum(exp and obs for exp, obs in zip(expected, observed, strict=True))
    fp = sum(not exp and obs for exp, obs in zip(expected, observed, strict=True))
    fn = sum(exp and not obs for exp, obs in zip(expected, observed, strict=True))
    tn = sum(not exp and not obs for exp, obs in zip(expected, observed, strict=True))
    return {
        "true_positive": tp,
        "false_positive": fp,
        "false_negative": fn,
        "true_negative": tn,
        "false_positive_rate": fp / (fp + tn) if fp + tn else None,
        "false_negative_rate": fn / (fn + tp) if fn + tp else None,
    }


def evaluate(root: Path) -> dict[str, Any]:
    """Run all fixtures; expected validity comes only from fixture declarations."""
    root.mkdir(parents=True, exist_ok=True)
    fixture_results = []
    permutation_cases: list[CaseResult] = []
    for spec in FIXTURES:
        orders = _evaluate_fixture(root, spec)
        permutation_cases.extend(orders)
        fixture_results.append(
            {
                "key": spec.key,
                "title": spec.title,
                "baseline_order": spec.baseline_order,
                "valid_orders": sorted(spec.valid_orders),
                "invalid_orders": sorted(spec.invalid_orders),
                "effects": {
                    name: effect.model_dump(mode="json")
                    for name, effect in (spec.effects or {}).items()
                },
                "required_dependencies": [
                    {
                        "source": source,
                        "target": target,
                        "type": dependency_type.value,
                        "resource": resource,
                    }
                    for source, target, dependency_type, resource in spec.dependencies
                ],
                "rationale": spec.rationale,
                "orders": [asdict(case) for case in orders],
            }
        )
    duplicate_cases, duplicate_metrics = _evaluate_duplicate(root)
    tamper_case, tamper_metrics = _evaluate_tamper(root)
    cases = list(permutation_cases)
    cases.extend((*duplicate_cases, tamper_case))

    baseline_orders = {spec.key: spec.baseline_order for spec in FIXTURES}
    valid_reorders = [
        case
        for case in cases
        if case.expected_dependency_replay_accept
        and case.case_id.split(":", maxsplit=1)[0] in baseline_orders
        and case.order != baseline_orders[case.case_id.split(":", maxsplit=1)[0]]
    ]
    invalid_edge_cases = [
        case
        for case in cases
        if case.case_id.startswith(("C:", "D:", "E:", "F:"))
        and not case.expected_dependency_replay_accept
    ]
    unknown_cases = [
        case
        for case in cases
        if case.case_id.startswith(("H:", "J:"))
        and not case.expected_dependency_replay_accept
    ]
    runtime_cases = [*cases]

    return {
        "benchmark": "dependency-aware-replay-v2",
        "schema_version": "2.0",
        "claim_scope": (
            "Exploratory evaluation of declared constraints, not proof of "
            "semantic independence."
        ),
        "fixture_count": len(FIXTURES) + 2,
        "permutation_case_count": sum(len(spec.all_orders) for spec in FIXTURES),
        "case_count": len(cases),
        "ground_truth": {
            "expected_valid_case_count": sum(
                case.expected_dependency_replay_accept for case in cases
            ),
            "expected_invalid_case_count": sum(
                not case.expected_dependency_replay_accept for case in cases
            ),
            "false_positive_and_false_negative_rates": {
                "strict_replay": _confusion(cases, "strict"),
                "dependency_aware_replay": _confusion(cases, "dependency"),
                "dependency_aware_comparison": _confusion(cases, "comparison"),
            },
        },
        "metrics": {
            "harmless_reorderings": {
                "expected": len(valid_reorders),
                "accepted": sum(
                    case.dependency_replay_accept for case in valid_reorders
                ),
            },
            "declared_dependency_violations": {
                "expected": len(invalid_edge_cases),
                "detected": sum(
                    not case.dependency_replay_accept for case in invalid_edge_cases
                ),
            },
            "unknown_effect_reorders": {
                "expected": len(unknown_cases),
                "rejected": sum(
                    not case.dependency_replay_accept for case in unknown_cases
                ),
            },
            **duplicate_metrics,
            **tamper_metrics,
            "mean_replay_runtime_ns": {
                "strict": sum(case.strict_runtime_ns for case in runtime_cases)
                / len(runtime_cases),
                "dependency_aware": sum(
                    case.dependency_runtime_ns for case in runtime_cases
                )
                / len(runtime_cases),
            },
        },
        "fixtures": fixture_results,
        "special_case_ground_truth": {
            "G": {
                "operations": ["send_notice"],
                "effects": {"send_notice": NOTICE_EFFECT.model_dump(mode="json")},
                "valid_interleavings": [],
                "expected_comparison_status": "failed",
                "reason": (
                    "A duplicate or retry of this complete external "
                    "non-idempotent operation is rejected."
                ),
            },
            "I": {
                "operations": ["tamper_source", "tamper_target"],
                "effects": {
                    name: effect.model_dump(mode="json")
                    for name, effect in TAMPER_EFFECTS.items()
                },
                "required_dependency": {
                    "source": TAMPER_EDGE[0],
                    "target": TAMPER_EDGE[1],
                    "type": TAMPER_EDGE[2].value,
                    "resource": TAMPER_EDGE[3],
                },
                "expected_comparison_status": "integrity_rejected",
                "reason": (
                    "Removing the recorded edge after integrity generation "
                    "must be detected before graph evaluation."
                ),
            },
        },
        "special_cases": [
            *(asdict(case) for case in duplicate_cases),
            asdict(tamper_case),
        ],
    }


def main() -> None:
    output = Path(__file__).with_name("results.json")
    with TemporaryDirectory(prefix="stepfork-dependency-v2-") as directory:
        results = evaluate(Path(directory))
    output.write_text(json.dumps(results, indent=2, sort_keys=True) + "\n")
    metrics = results["metrics"]
    print(
        f"V2: {results['case_count']} cases, "
        f"{metrics['harmless_reorderings']['accepted']}/"
        f"{metrics['harmless_reorderings']['expected']} harmless reorders; "
        f"{metrics['declared_dependency_violations']['detected']}/"
        f"{metrics['declared_dependency_violations']['expected']} "
        "dependency violations rejected"
    )
    print(f"Results: {output}")


if __name__ == "__main__":
    main()
