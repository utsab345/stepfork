"""Execute the offline, maintainer-authored Stepfork-Bench dataset."""

from __future__ import annotations

import argparse
import hashlib
import inspect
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
DATASET = Path(__file__).with_name("dataset")
CONFIG_PATH = DATASET / "experiment_config.json"
sys.path.insert(0, str(ROOT / "src"))

from stepfork import ReplaySession, trace_tool  # noqa: E402
from stepfork.evaluation import EvaluationSpec, evaluate_observation  # noqa: E402
from stepfork.evaluation.observation import observation_from_trace  # noqa: E402
from stepfork.trace import (  # noqa: E402
    EvidenceManifest,
    RetrievalEvidenceRecord,
    RetrievalItem,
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
    validate_trace,
)
from stepfork.version import __version__  # noqa: E402


def load_dataset() -> tuple[dict[str, Any], list[dict[str, Any]]]:
    manifest = json.loads((DATASET / "manifest.json").read_text(encoding="utf-8"))
    provenance = json.loads((DATASET / "provenance.json").read_text(encoding="utf-8"))
    if (
        provenance["schema_version"] != "1.0"
        or provenance["dataset_id"] != manifest["dataset_id"]
        or provenance["current_status"]
        != "maintainer-authored-pending-independent-review"
    ):
        raise ValueError("unsupported or inconsistent dataset provenance")
    if provenance["external_authors"] or provenance["independent_reviewers"]:
        raise ValueError("dataset provenance claims unsupported external participation")
    tasks = []
    for entry in manifest["tasks"]:
        task = json.loads((DATASET / entry["path"]).read_text(encoding="utf-8"))
        if (
            task["task"]["id"] != entry["id"]
            or task["task"]["category"] != entry["category"]
        ):
            raise ValueError(f"manifest/task mismatch: {entry['id']}")
        tasks.append(task)
    if len(tasks) != manifest["task_count"] or len(
        {t["task"]["id"] for t in tasks}
    ) != len(tasks):
        raise ValueError("dataset task count or identifiers are invalid")
    counts = {
        name: sum(t["task"]["category"] == name for t in tasks)
        for name in manifest["categories"]
    }
    if counts != manifest["categories"]:
        raise ValueError(f"category counts mismatch: {counts}")
    for task in tasks:
        provenance = task["provenance"]
        if (
            provenance["task_author"] != "project_maintainer"
            or provenance["review_status"] != "pending_independent_review"
            or provenance["reviewer"] is not None
        ):
            raise ValueError(
                f"invalid/unsupported provenance metadata: {task['task']['id']}"
            )
        if len(task["mutations"]) < 3:
            raise ValueError(f"fewer than three mutations: {task['task']['id']}")
    return manifest, tasks


def make_trace(task: dict[str, Any]) -> tuple[Trace, EvidenceManifest | None]:
    data = task["baseline"]
    run_id = data["run_id"]
    fixed = datetime(2025, 1, 1, tzinfo=UTC)
    trace = Trace(agent_name=data["agent_name"])
    trace.add(RunStart(input={"request": data["request"]}))
    for step in data["steps"]:
        trace.add(ToolCall(name=step["tool"], input=step["args"]))
        trace.add(ToolResult(name=step["tool"], output=step["result"]))
    trace.add(RunEnd(run_status=RunStatus.COMPLETED, output=data["output"]))
    trace = trace.model_copy(
        update={
            "run_id": run_id,
            "created_at": fixed,
            "events": [
                e.model_copy(
                    update={
                        "id": f"{run_id}-event-{i:02d}",
                        "run_id": run_id,
                        "timestamp": fixed,
                    }
                )
                for i, e in enumerate(trace.events)
            ],
        }
    )
    if not task["claims"]["retrieval_required"]:
        return trace, None
    docs = task["claims"]["retrieval_documents"]
    items = [
        RetrievalItem(item_digest=f"sha256:{doc}", document_id=doc) for doc in docs
    ]
    evidence = EvidenceManifest(
        records=[
            RetrievalEvidenceRecord(
                evidence_id=f"{run_id}-evidence",
                run_id=run_id,
                event_id=trace.events[0].id,
                retriever="fixture-retriever",
                result_count=len(docs),
                query=RetrievalQuery(
                    query=data["request"], query_digest=query_digest(data["request"])
                ),
                results=RetrievalResults(
                    items=[
                        RetrievalObservedItem(item_digest=item.item_digest, rank=i + 1)
                        for i, item in enumerate(items)
                    ]
                ),
                items=items,
            )
        ]
    )
    return trace, evidence


def make_specs(task: dict[str, Any]) -> dict[str, EvaluationSpec]:
    baseline = task["baseline"]
    claims = task["claims"]
    message_key = "answer" if "answer" in baseline["output"] else "message"
    output_subset = {
        key: baseline["output"][key]
        for key in (message_key,)
        if key in baseline["output"]
    }
    trajectory = {"sequence": claims["required_sequence"]}
    claim_trajectory = {
        **trajectory,
        "arguments": claims["required_arguments"],
        "outputs": claims["required_tool_outputs"],
    }
    claim_spec: dict[str, Any] = {
        "name": f"{task['task']['id']}: claim-pinned",
        "description": task["task"]["specification"],
        "output": {"subset": output_subset},
        "trajectory": claim_trajectory,
    }
    if claims["retrieval_required"]:
        claim_spec["retrieval"] = {
            "required_evidence": True,
            "min_records": 1,
            "min_items": 1 if claims["retrieval_documents"] else 0,
        }
        if claims["retrieval_documents"]:
            claim_spec["retrieval"]["required_document_ids"] = claims[
                "retrieval_documents"
            ]
    return {
        "output_assertions": EvaluationSpec.model_validate(
            {"name": "output-only", "output": {"subset": output_subset}}
        ),
        "trajectory_assertions": EvaluationSpec.model_validate(
            {"name": "trajectory-only", "trajectory": trajectory}
        ),
        "run_pinned_assertions": EvaluationSpec.model_validate(
            {
                "name": "run-pinned",
                "output": {"equals": baseline["output"]},
                "trajectory": {
                    "sequence": claims["required_sequence"],
                    "arguments": claims["required_arguments"],
                    "outputs": claims["required_tool_outputs"],
                },
            }
        ),
        "claim_pinned_assertions": EvaluationSpec.model_validate(claim_spec),
    }


def apply_fixture_mutation(trace: Trace, mutation: dict[str, Any]) -> Trace:
    events = list(trace.events)
    step = mutation["step"]
    call_index = 1 + step * 2
    result_index = call_index + 1
    if mutation["kind"] == "missing_tool_call":
        del events[call_index : call_index + 2]
    elif mutation["kind"] == "tool_argument_change":
        call = events[call_index]
        changed = dict(call.input)
        changed[mutation["field"]] = mutation["value"]
        events[call_index] = call.model_copy(update={"input": changed})
    elif mutation["kind"] == "tool_response_change":
        result = events[result_index]
        changed = dict(result.output)
        changed[mutation["field"]] = mutation["value"]
        events[result_index] = result.model_copy(update={"output": changed})
    else:
        raise ValueError(f"unknown mutation kind: {mutation['kind']}")
    normalized = [
        event.model_copy(update={"step": i}) for i, event in enumerate(events)
    ]
    mutant = trace.model_copy(update={"events": normalized})
    return mutant.model_copy(update={"totals": mutant._computed_totals()})


def run_frozen_replay(trace: Trace, repetitions: int) -> list[int]:
    # Replay the recorded call sequence through dynamically named tools; their
    # bodies fail if replay ever invokes live behavior.
    calls = [(e.name, e.input) for e in trace.events if isinstance(e, ToolCall)]
    results = []
    for _rep in range(repetitions):
        with tempfile.TemporaryDirectory(prefix="stepfork-bench-") as d:
            path = Path(d) / "fixture.sftrace"
            trace.save(path, status=RunStatus.COMPLETED)
            functions = {}
            for name, args in calls:
                if name not in functions:

                    def body(**kwargs: Any) -> None:
                        raise AssertionError("frozen replay invoked live tool")

                    body.__signature__ = inspect.Signature(
                        inspect.Parameter(key, inspect.Parameter.KEYWORD_ONLY)
                        for key in args
                    )
                    functions[name] = trace_tool(name=name)(body)
            started = time.perf_counter_ns()
            with ReplaySession.from_trace(path) as replay:
                for name, args in calls:
                    functions[name](**args)
                replay.verify_complete()
            results.append(time.perf_counter_ns() - started)
    return results


def execute(output: Path, repetitions: int | None = None) -> dict[str, Any]:
    manifest, tasks = load_dataset()
    config_bytes = CONFIG_PATH.read_bytes()
    config = json.loads(config_bytes)
    if config["schema_version"] != "1.0":
        raise ValueError("unsupported dataset experiment config")
    repetitions = repetitions or config["evaluation_repetitions_per_case"]
    strategy_names = [
        "output_assertions",
        "trajectory_assertions",
        "run_pinned_assertions",
        "claim_pinned_assertions",
    ]
    cases: list[dict[str, Any]] = []
    benign_cases: list[dict[str, Any]] = []
    task_results: dict[str, Any] = {}
    for task in tasks:
        task_id = task["task"]["id"]
        trace, evidence = make_trace(task)
        if not validate_trace(trace, strict=True).valid:
            raise ValueError(f"invalid baseline trace: {task_id}")
        specs = make_specs(task)
        baseline_observation = observation_from_trace(trace, evidence=evidence)
        if not all(
            evaluate_observation(baseline_observation, spec).passed
            for spec in specs.values()
        ):
            raise ValueError(f"baseline fails a strategy: {task_id}")
        task_rows = []
        for mutation in task["mutations"]:
            mutation_error = None
            try:
                mutant = apply_fixture_mutation(trace, mutation)
                validation = validate_trace(mutant, strict=True)
                if not validation.valid:
                    mutation_error = validation.model_dump_json()
            except Exception as exc:
                mutant = trace
                mutation_error = f"{type(exc).__name__}: {exc}"
            if mutation_error is not None:
                for strategy in specs:
                    row = {
                        "task_id": task_id,
                        "category": task["task"]["category"],
                        "strategy": strategy,
                        "mutation_id": mutation["id"],
                        "mutation_kind": mutation["kind"],
                        "ground_truth": mutation["ground_truth"],
                        "status": "invalid",
                        "false_negative": False,
                        "error": mutation_error,
                        "median_evaluation_ns": None,
                        "repetitions": 0,
                    }
                    cases.append(row)
                    task_rows.append(row)
                continue
            observation = observation_from_trace(mutant, evidence=evidence)
            claim_report = evaluate_observation(
                observation, specs["claim_pinned_assertions"]
            )
            expected_claim_pass = mutation["expected_outcome"] == "claim_pinned_accept"
            if claim_report.passed != expected_claim_pass:
                raise ValueError(
                    f"ground-truth claim outcome mismatch: {mutation['id']}"
                )
            for strategy, spec in specs.items():
                samples = []
                decisions = []
                for _ in range(repetitions):
                    started = time.perf_counter_ns()
                    decisions.append(evaluate_observation(observation, spec).passed)
                    samples.append(time.perf_counter_ns() - started)
                if len(set(decisions)) != 1:
                    raise ValueError("nondeterministic evaluator result")
                status = "survived" if decisions[0] else "killed"
                row = {
                    "task_id": task_id,
                    "category": task["task"]["category"],
                    "strategy": strategy,
                    "mutation_id": mutation["id"],
                    "mutation_kind": mutation["kind"],
                    "ground_truth": mutation["ground_truth"],
                    "status": status,
                    "false_negative": status == "survived",
                    "median_evaluation_ns": int(statistics.median(samples)),
                    "repetitions": repetitions,
                }
                cases.append(row)
                task_rows.append(row)
        benign_trace = trace.model_copy(deep=True)
        end = benign_trace.events[-1]
        benign_output = dict(end.output)
        benign_output["_debug_ref"] = "volatile-0001"
        benign_trace.events[-1] = end.model_copy(update={"output": benign_output})
        benign_observation = observation_from_trace(benign_trace, evidence=evidence)
        for strategy, spec in specs.items():
            passed = evaluate_observation(benign_observation, spec).passed
            if strategy == "claim_pinned_assertions" and not passed:
                raise ValueError(f"benign alternative violates task claims: {task_id}")
            row = {
                "task_id": task_id,
                "category": task["task"]["category"],
                "strategy": strategy,
                "accepted": passed,
                "false_positive": not passed,
                "false_positive_rate": int(not passed),
            }
            benign_cases.append(row)
        task_results[task_id] = aggregate(task_rows)
    aggregates = {
        strategy: aggregate([r for r in cases if r["strategy"] == strategy])
        for strategy in strategy_names
    }
    by_kind = {
        kind: {
            strategy: aggregate(
                [
                    r
                    for r in cases
                    if r["strategy"] == strategy and r["mutation_kind"] == kind
                ]
            )
            for strategy in strategy_names
        }
        for kind in sorted({r["mutation_kind"] for r in cases})
    }
    replay_rows = []
    for task in tasks:
        trace, _ = make_trace(task)
        timings = run_frozen_replay(trace, repetitions)
        replay_rows.append(
            {
                "task_id": task["task"]["id"],
                "runs": repetitions,
                "median_replay_ns": int(statistics.median(timings)),
            }
        )
    frozen_aggregate = {
        "mutation_detection_rate": None,
        "mutation_survival_rate": None,
        "invalid_mutation_rate": None,
        "reason": (
            "Frozen replay supplies recorded dependency outputs; mutation "
            "classification requires an assertion oracle and is therefore "
            "not applicable to this control."
        ),
    }
    task_hashes = {
        entry["id"]: hashlib.sha256((DATASET / entry["path"]).read_bytes()).hexdigest()
        for entry in manifest["tasks"]
    }
    result = {
        "benchmark": "Stepfork-Bench executable dataset",
        "schema_version": "1.0",
        "classification": manifest["classification"],
        "dataset_id": manifest["dataset_id"],
        "dataset_manifest_sha256": hashlib.sha256(
            (DATASET / "manifest.json").read_bytes()
        ).hexdigest(),
        "task_fixture_sha256": task_hashes,
        "experiment_config": config,
        "experiment_config_sha256": hashlib.sha256(config_bytes).hexdigest(),
        "runner_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "lockfile_sha256": hashlib.sha256((ROOT / "uv.lock").read_bytes()).hexdigest(),
        "environment": {
            "python": platform.python_version(),
            "implementation": platform.python_implementation(),
            "platform": platform.platform(),
            "processor": platform.processor() or None,
            "cpu_count": os.cpu_count(),
            "stepfork_version": __version__,
            "source_revision": subprocess.check_output(
                ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
            ).strip(),
            "worktree_modified": bool(
                subprocess.check_output(
                    ["git", "status", "--porcelain"], cwd=ROOT, text=True
                ).strip()
            ),
        },
        "task_count": len(tasks),
        "task_authorship": {
            "author": "project_maintainer",
            "independent_review": "pending",
        },
        "strategy_aggregates": aggregates,
        "by_mutation_kind": by_kind,
        "per_task": task_results,
        "per_task_mutations": cases,
        "benign_alternatives": {
            "aggregate": {
                strategy: aggregate_false_positives(
                    [r for r in benign_cases if r["strategy"] == strategy]
                )
                for strategy in strategy_names
            },
            "cases": benign_cases,
        },
        "frozen_replay": {
            "interpretation": (
                "replay control; it reproduces recorded outputs and does not "
                "classify mutants as detected/survived"
            ),
            "aggregate": frozen_aggregate,
            "per_task": replay_rows,
        },
        "measurement": {
            "evaluation_repetitions_per_case": repetitions,
            "timing_is_descriptive": True,
            "timings_excluded_from_deterministic_comparison": True,
        },
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return result


def aggregate(rows: list[dict[str, Any]]) -> dict[str, Any]:
    killed = sum(row["status"] == "killed" for row in rows)
    survived = sum(row["status"] == "survived" for row in rows)
    invalid = sum(row["status"] == "invalid" for row in rows)
    valid = killed + survived
    return {
        "killed": killed,
        "survived": survived,
        "invalid": invalid,
        "valid_mutations": valid,
        "mutation_detection_rate": round(killed / valid, 6) if valid else None,
        "mutation_survival_rate": round(survived / valid, 6) if valid else None,
        "invalid_mutation_rate": round(invalid / len(rows), 6) if rows else None,
        "false_negative_rate": round(survived / valid, 6) if valid else None,
    }


def aggregate_false_positives(rows: list[dict[str, Any]]) -> dict[str, Any]:
    false_positives = sum(row["false_positive"] for row in rows)
    return {
        "benign_cases": len(rows),
        "false_positives": false_positives,
        "false_positive_rate": round(false_positives / len(rows), 6) if rows else None,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DATASET / "results.json")
    parser.add_argument("--repetitions", type=int, default=None)
    args = parser.parse_args()
    if args.repetitions is not None and args.repetitions < 1:
        parser.error("--repetitions must be positive")
    result = execute(args.output, args.repetitions)
    print(
        f"Wrote {result['task_count']} tasks and "
        f"{len(result['per_task_mutations'])} task-mutation-strategy rows "
        f"to {args.output}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
