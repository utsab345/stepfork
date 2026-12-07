"""Run the offline Stepfork-Bench pilot and emit descriptive JSON results.

From the repository root: ``uv run python research/stepfork_bench/run.py``.
No agent model, network access, GPU, or external service is used.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import statistics
import subprocess
import sys
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
CONFIG_PATH = Path(__file__).with_name("config.json")
sys.path.insert(0, str(ROOT / "src"))

from stepfork import ReplaySession, trace_tool  # noqa: E402
from stepfork.evaluation import EvaluationSpec, evaluate_observation  # noqa: E402
from stepfork.evaluation.observation import observation_from_trace  # noqa: E402
from stepfork.mutation.models import MutationKind  # noqa: E402
from stepfork.mutation.operators import apply_mutation, generate_mutations  # noqa: E402
from stepfork.trace import (  # noqa: E402
    EvidenceManifest,
    RetrievalEvidenceRecord,
    RetrievalObservedItem,
    RetrievalQuery,
    RetrievalResults,
    RunEnd,
    RunStart,
    RunStatus,
    ToolCall,
    ToolResult,
    Trace,
    query_digest,
    validate_evidence_manifest,
    validate_trace,
)
from stepfork.version import __version__  # noqa: E402

KINDS = (
    MutationKind.TOOL_ARGUMENTS,
    MutationKind.MISSING_TOOL_CALL,
    MutationKind.ALTERED_TOOL_RESPONSE,
    MutationKind.REORDERED_CALLS,
    MutationKind.CHANGED_OUTPUT,
    MutationKind.MISSING_RETRIEVAL_EVIDENCE,
)


@trace_tool(name="lookup_order")
def _lookup_order(order_id: str) -> dict[str, str]:
    raise AssertionError("frozen replay unexpectedly executed lookup_order")


@trace_tool(name="refund")
def _refund(order_id: str, amount: int) -> dict[str, bool]:
    raise AssertionError("frozen replay unexpectedly executed refund")


def fixture() -> tuple[Trace, EvidenceManifest]:
    """A fixed, model-free support task with one incidental telemetry field."""
    trace = Trace(agent_name="stepfork-bench-refund")
    trace.add(RunStart(input={"request": "refund order 17"}))
    trace.add(ToolCall(name="lookup_order", input={"order_id": "17"}))
    trace.add(ToolResult(name="lookup_order", output={"status": "delivered"}))
    trace.add(ToolCall(name="refund", input={"order_id": "17", "amount": 12}))
    trace.add(ToolResult(name="refund", output={"accepted": True}))
    trace.add(
        RunEnd(
            run_status=RunStatus.COMPLETED,
            output={"message": "Refund issued", "debug_ref": "trace-0001"},
        )
    )
    fixed_time = datetime(2025, 1, 1, tzinfo=UTC)
    trace = trace.model_copy(
        update={
            "run_id": "bench-run-refund-001",
            "created_at": fixed_time,
            "events": [
                event.model_copy(
                    update={
                        "id": f"bench-event-{index:02d}",
                        "run_id": "bench-run-refund-001",
                        "timestamp": fixed_time,
                    }
                )
                for index, event in enumerate(trace.events)
            ],
        }
    )
    evidence = EvidenceManifest(
        records=[
            RetrievalEvidenceRecord(
                evidence_id="ev-1",
                run_id=trace.run_id,
                event_id=trace.events[0].id,
                retriever="support-kb",
                result_count=1,
                query=RetrievalQuery(
                    query="refund policy order 17",
                    query_digest=query_digest("refund policy order 17"),
                ),
                results=RetrievalResults(
                    items=[RetrievalObservedItem(item_digest="sha256:item", rank=1)]
                ),
            )
        ]
    )
    return trace, evidence


def specs() -> dict[str, EvaluationSpec]:
    return {
        "output_assertions": EvaluationSpec.model_validate(
            {
                "name": "output-only",
                "output": {"subset": {"message": "Refund issued"}},
            }
        ),
        "trajectory_assertions": EvaluationSpec.model_validate(
            {
                "name": "trajectory-only",
                "trajectory": {
                    "sequence": ["lookup_order", "refund"],
                    "arguments": [
                        {"name": "lookup_order", "value": {"order_id": "17"}},
                        {"name": "refund", "value": {"order_id": "17", "amount": 12}},
                    ],
                },
            }
        ),
        "run_pinned_assertions": EvaluationSpec.model_validate(
            {
                "name": "run-pinned",
                "output": {
                    "equals": {"message": "Refund issued", "debug_ref": "trace-0001"}
                },
                "trajectory": {
                    "sequence": ["lookup_order", "refund"],
                    "arguments": [
                        {"name": "lookup_order", "value": {"order_id": "17"}},
                        {"name": "refund", "value": {"order_id": "17", "amount": 12}},
                    ],
                    "outputs": [
                        {"name": "lookup_order", "value": {"status": "delivered"}},
                        {"name": "refund", "value": {"accepted": True}},
                    ],
                },
            }
        ),
        "claim_pinned_assertions": EvaluationSpec.model_validate(
            {
                "name": "claim-pinned",
                "description": (
                    "Refund only this delivered order for the requested amount "
                    "and use supporting evidence."
                ),
                "output": {"subset": {"message": "Refund issued"}},
                "trajectory": {
                    "sequence": ["lookup_order", "refund"],
                    "arguments": [
                        {"name": "lookup_order", "value": {"order_id": "17"}},
                        {"name": "refund", "value": {"order_id": "17", "amount": 12}},
                    ],
                    "outputs": [
                        {"name": "lookup_order", "value": {"status": "delivered"}},
                        {"name": "refund", "value": {"accepted": True}},
                    ],
                },
                "retrieval": {
                    "required_evidence": True,
                    "min_records": 1,
                    "min_items": 1,
                },
            }
        ),
    }


def mutate_evidence(evidence: EvidenceManifest) -> EvidenceManifest:
    return evidence.model_copy(update={"records": []})


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="write JSON here (default: stdout)")
    args = parser.parse_args()
    config_bytes = CONFIG_PATH.read_bytes()
    config = json.loads(config_bytes)
    if config["schema_version"] != "0.1":
        raise SystemExit("unsupported experiment configuration schema")
    mutation_kinds = tuple(MutationKind(kind) for kind in config["mutation_kinds"])
    if set(mutation_kinds) != set(KINDS):
        raise SystemExit(
            "experiment config must enumerate each supported mutation kind"
        )
    if config["evaluation_repetitions"] < 1 or config["frozen_replay_repetitions"] < 1:
        raise SystemExit("experiment repetition counts must be positive")
    trace, evidence = fixture()
    test_specs = specs()
    baseline = observation_from_trace(trace, evidence=evidence)
    trace_validation = validate_trace(trace, strict=True)
    evidence_issues = validate_evidence_manifest(evidence, trace, verify_digests=True)
    if not trace_validation.valid or evidence_issues:
        raise SystemExit(
            "baseline trace/evidence invalid: "
            f"{trace_validation.model_dump_json()} {evidence_issues}"
        )
    if any(
        not evaluate_observation(baseline, spec).passed for spec in test_specs.values()
    ):
        raise SystemExit("benchmark fixture does not pass its baseline specifications")
    baseline_runtime: dict[str, dict[str, int]] = {}
    for name, spec in test_specs.items():
        durations = []
        for _ in range(config["evaluation_repetitions"]):
            started = time.perf_counter_ns()
            observation = observation_from_trace(trace, evidence=evidence)
            evaluate_observation(observation, spec)
            durations.append(time.perf_counter_ns() - started)
        baseline_runtime[name] = {
            "median_evaluation_ns": int(statistics.median(durations)),
            "max_evaluation_ns": max(durations),
            "repetitions": len(durations),
        }

    mutations: list[tuple[Any, Trace, EvidenceManifest, str | None]] = []
    generated = generate_mutations(
        trace, kinds=[kind for kind in mutation_kinds if kind is not KINDS[-1]]
    )
    for kind in mutation_kinds:
        if kind is KINDS[-1]:
            continue
        candidates = [item for item in generated if item.kind is kind]
        if kind is MutationKind.CHANGED_OUTPUT:
            candidates = [item for item in candidates if item.path == ("message",)]
        first = candidates[0] if candidates else None
        if first is not None:
            try:
                changed_trace = apply_mutation(trace, first)
            except Exception as exc:
                mutations.append(
                    (first, trace, evidence, f"{type(exc).__name__}: {exc}")
                )
            else:
                mutations.append((first, changed_trace, evidence, None))
    evidence_mutation = next(
        iter(
            generate_mutations(
                trace,
                evidence=evidence,
                kinds=[MutationKind.MISSING_RETRIEVAL_EVIDENCE],
            )
        ),
        None,
    )
    if evidence_mutation is not None:
        mutations.append((evidence_mutation, trace, mutate_evidence(evidence), None))
    if len(mutations) != len(mutation_kinds) or {
        mutation.kind for mutation, _, _, _ in mutations
    } != set(mutation_kinds):
        raise SystemExit(
            "fixture did not produce exactly one valid candidate per operator"
        )

    rows: list[dict[str, Any]] = []
    for mutation, changed_trace, changed_evidence, application_error in mutations:
        for strategy, spec in test_specs.items():
            durations: list[int] = []
            decisions: list[bool] = []
            invalid = application_error
            if invalid is None:
                trace_validation = validate_trace(changed_trace, strict=True)
                evidence_issues = validate_evidence_manifest(
                    changed_evidence, changed_trace, verify_digests=True
                )
                if not trace_validation.valid or evidence_issues:
                    invalid = (
                        f"trace issues={trace_validation.model_dump(mode='json')}; "
                        f"evidence issues={evidence_issues}"
                    )
            for _ in range(config["evaluation_repetitions"]):
                started = time.perf_counter_ns()
                try:
                    if invalid is None:
                        observation = observation_from_trace(
                            changed_trace, evidence=changed_evidence
                        )
                        decisions.append(evaluate_observation(observation, spec).passed)
                except Exception as exc:  # reported separately; never counted as killed
                    if invalid is None:
                        invalid = f"{type(exc).__name__}: {exc}"
                durations.append(time.perf_counter_ns() - started)
            if decisions and len(set(decisions)) != 1:
                invalid = "evaluator returned inconsistent decisions for a fixed case"
            status = (
                "invalid"
                if invalid is not None
                or len(decisions) != config["evaluation_repetitions"]
                else "killed"
                if not decisions[-1]
                else "survived"
            )
            rows.append(
                {
                    "task_id": config["task_id"],
                    "strategy": strategy,
                    "mutation_id": mutation.mutation_id,
                    "mutation_kind": mutation.kind.value,
                    "ground_truth": "spec_violation",
                    "status": status,
                    "false_negative": status == "survived",
                    "error": invalid,
                    "median_evaluation_ns": int(statistics.median(durations)),
                    "max_evaluation_ns": max(durations),
                    "repetitions": config["evaluation_repetitions"],
                }
            )

    # Frozen replay is a replay control, not a specification assertion.
    replay_durations = []
    for _ in range(config["frozen_replay_repetitions"]):
        started = time.perf_counter_ns()
        with tempfile.TemporaryDirectory(prefix="stepfork-bench-") as directory:
            bundle = Path(directory) / "fixture.sftrace"
            trace.save(bundle, status=RunStatus.COMPLETED)
            with ReplaySession.from_trace(bundle) as replay:
                first = _lookup_order("17")
                second = _refund("17", 12)
                replay.verify_complete()
            same = first == {"status": "delivered"} and second == {"accepted": True}
        replay_durations.append(time.perf_counter_ns() - started)
        if not same:
            raise SystemExit("frozen replay output differed from the fixture")

    strategies: dict[str, dict[str, int | float | None]] = {}
    for name in [*test_specs, "frozen_replay"]:
        chosen = [row for row in rows if row["strategy"] == name]
        denominator = sum(row["status"] in {"killed", "survived"} for row in chosen)
        killed = sum(row["status"] == "killed" for row in chosen)
        strategies[name] = {
            "killed": killed,
            "survived": sum(row["status"] == "survived" for row in chosen),
            "invalid": sum(row["status"] == "invalid" for row in chosen),
            "scored_mutations": denominator,
            "mutation_detection_rate": round(killed / denominator, 6)
            if denominator
            else None,
            "mutation_survival_rate": round(
                sum(row["status"] == "survived" for row in chosen) / denominator, 6
            )
            if denominator
            else None,
            "false_negative_rate": round(
                sum(row["false_negative"] for row in chosen) / denominator, 6
            )
            if denominator
            else None,
            "invalid_mutation_rate": round(
                sum(row["status"] == "invalid" for row in chosen) / len(chosen), 6
            )
            if chosen
            else None,
        }
    strategies["frozen_replay"].update(
        {
            "mutations_rejected": 0,
            "replay_runs": config["frozen_replay_repetitions"],
            "median_replay_control_ns": int(statistics.median(replay_durations)),
        }
    )
    by_mutation: dict[str, dict[str, dict[str, int | float | None]]] = {}
    for kind in mutation_kinds:
        by_mutation[kind.value] = {}
        for strategy in test_specs:
            selected = [
                row
                for row in rows
                if row["mutation_kind"] == kind.value and row["strategy"] == strategy
            ]
            killed = sum(row["status"] == "killed" for row in selected)
            survived = sum(row["status"] == "survived" for row in selected)
            invalid = sum(row["status"] == "invalid" for row in selected)
            denominator = killed + survived
            by_mutation[kind.value][strategy] = {
                "killed": killed,
                "survived": survived,
                "invalid": invalid,
                "scored_mutations": denominator,
                "mutation_detection_rate": round(killed / denominator, 6)
                if denominator
                else None,
                "mutation_survival_rate": round(survived / denominator, 6)
                if denominator
                else None,
                "invalid_mutation_rate": round(invalid / len(selected), 6)
                if selected
                else None,
                "false_negative_rate": round(survived / denominator, 6)
                if denominator
                else None,
            }
    benign_trace = trace.model_copy(deep=True)
    benign_end = benign_trace.events[-1]
    if isinstance(benign_end, RunEnd):
        benign_trace.events[-1] = benign_end.model_copy(
            update={"output": {"message": "Refund issued"}}
        )
    benign: dict[str, dict[str, Any]] = {}
    benign_observation = observation_from_trace(benign_trace, evidence=evidence)
    for name, spec in test_specs.items():
        started = time.perf_counter_ns()
        report = evaluate_observation(benign_observation, spec)
        benign[name] = {
            "accepted": report.passed,
            "false_positive": not report.passed,
            "false_positive_rate": 0 if report.passed else 1,
            "evaluation_ns": time.perf_counter_ns() - started,
        }
    per_task = {
        config["task_id"]: {
            strategy: {
                **metrics,
                "false_negative_rate": round(
                    metrics["survived"] / metrics["scored_mutations"], 6
                )
                if metrics["scored_mutations"]
                else None,
                "invalid_mutation_rate": round(metrics["invalid"] / len(mutations), 6)
                if mutations
                else None,
            }
            for strategy, metrics in strategies.items()
        }
    }
    result = {
        "benchmark": "Stepfork-Bench pilot",
        "schema_version": "0.1",
        "classification": "controlled synthetic pilot; not an adoption or field study",
        "environment": {
            "python": platform.python_version(),
            "implementation": platform.python_implementation(),
            "platform": platform.platform(),
            "stepfork_version": __version__,
            "processor": platform.processor() or None,
            "cpu_count": os.cpu_count(),
            "source_revision": subprocess.check_output(
                ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
            ).strip(),
            "worktree_modified": bool(
                subprocess.check_output(
                    ["git", "status", "--porcelain"], cwd=ROOT, text=True
                ).strip()
            ),
        },
        "experiment_config": config,
        "experiment_config_sha256": hashlib.sha256(config_bytes).hexdigest(),
        "fixture_count": 1,
        "mutant_count": len(mutations),
        "evaluation_repetitions_per_case": config["evaluation_repetitions"],
        "strategies": strategies,
        "aggregate": strategies,
        "by_mutation_kind": by_mutation,
        "baseline_evaluation_runtime": baseline_runtime,
        "per_task": per_task,
        "benign_alternative": {
            "description": (
                "remove incidental debug_ref while preserving the task claim"
            ),
            "outcomes": benign,
        },
        "cases": rows,
    }
    rendered = json.dumps(result, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8")
    else:
        print(rendered, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
