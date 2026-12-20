"""V2.4 independent evaluation runner for visible V2.1 development cases."""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import re
import tempfile
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass, fields, is_dataclass
from datetime import UTC, datetime
from enum import Enum
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from research.benchmark.v2 import generator
from research.benchmark.v2.assertions import read_sqlite_state
from research.benchmark.v2.cases import (
    CASES,
    OUTPUT_PAYLOAD_SENSITIVE,
    OUTPUT_SEQUENCE_SENSITIVE,
)
from research.benchmark.v2.metrics import (
    APPROACHES,
    compute_metrics,
)
from research.benchmark.v2.metrics import (
    Observation as MetricObservation,
)
from research.benchmark.v2.models import CaseSpec, SemanticLabel, Verdict
from research.benchmark.v2.simulator import simulate
from stepfork import __version__ as STEPFORK_VERSION
from stepfork.dependency import compare_traces_dependency_aware
from stepfork.evaluation import (
    ArgumentExpectation,
    EvaluationSpec,
    TrajectoryExpectation,
    evaluate_bundle,
)
from stepfork.replay import ReplaySession

RUNNER_VERSION = "v2.4-evaluation-runner"
RESULTS_SCHEMA = "stepfork/v2-evaluation-results"
DEFAULT_RESULTS_PATH = Path("research/benchmark/V2_EVALUATION_RESULTS.json")

APPROACH_KEY = {
    "output-only": "output",
    "frozen-replay": "frozen",
    "dependency-aware": "dependency",
    "external-state": "external",
}

STATUS_TO_VERDICT = {
    "passed": Verdict.PASS,
    "failed": Verdict.FAIL,
    "uncertain": Verdict.UNCERTAIN,
}

DEPENDENCY_LIST_COUNT_FIELDS = (
    "reordered",
    "validated_edges",
    "violated_edges",
    "unresolved_edges",
    "side_effect_conflicts",
    "missing_calls",
    "duplicate_calls",
    "unexpected_calls",
    "changed_calls",
    "retry_findings",
)
DEPENDENCY_STRING_LIST_FIELDS = (
    "unknown_effects",
    "graph_errors",
    "diagnostics",
    "uncertainty_notes",
)
EVENT_ID_PATTERN = re.compile(r"evt_[0-9a-f]{32}")


@dataclass(frozen=True)
class Observation:
    case_id: str
    class_id: int
    split: str
    approach: str
    semantic: str
    expected_verdict: str
    actual_verdict: str
    details: dict[str, Any]
    trace_hashes: dict[str, dict[str, str]]
    artifact_paths: dict[str, str]

    def to_metric_observation(self) -> MetricObservation:
        return MetricObservation(
            case_id=self.case_id,
            class_id=self.class_id,
            split=self.split,
            approach=self.approach,
            semantic=SemanticLabel(self.semantic),
            expected_verdict=Verdict(self.expected_verdict),
            actual_verdict=Verdict(self.actual_verdict),
        )


def _jsonable(value: Any) -> Any:
    if isinstance(value, BaseModel):
        return value.model_dump(mode="json")
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, Mapping):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set, frozenset)):
        return [_jsonable(item) for item in value]
    if is_dataclass(value) and not isinstance(value, type):
        return {
            item.name: _jsonable(getattr(value, item.name)) for item in fields(value)
        }
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return str(value)


def _relative(path: str | Path, root: Path) -> str:
    item = Path(path)
    try:
        return item.relative_to(root).as_posix()
    except ValueError:
        return item.as_posix()


def _case_paths(root: Path, case: CaseSpec) -> dict[str, Path]:
    case_dir = root / case.case_id
    return {
        "baseline_trace": case_dir / "baseline" / "trace.sftrace",
        "candidate_trace": case_dir / "candidate" / "trace.sftrace",
        "baseline_state_snapshot": (case_dir / "baseline" / "state_snapshot.json"),
        "candidate_state_snapshot": (case_dir / "candidate" / "state_snapshot.json"),
        "candidate_db": case_dir / "candidate" / "state.sqlite",
        "candidate_fs": case_dir / "candidate" / "fs",
    }


def build_output_spec(case: CaseSpec) -> EvaluationSpec:
    counts: dict[str, int] = dict(Counter(call.tool for call in case.baseline_calls))
    sequence = (
        [call.tool for call in case.baseline_calls]
        if case.case_id in OUTPUT_SEQUENCE_SENSITIVE
        else None
    )
    arguments: list[ArgumentExpectation] = []
    if case.case_id in OUTPUT_PAYLOAD_SENSITIVE:
        occurrences: Counter[str] = Counter()
        for call in case.baseline_calls:
            occurrences[call.tool] += 1
            arguments.append(
                ArgumentExpectation(
                    name=call.tool,
                    value=dict(call.args),
                    occurrence=occurrences[call.tool],
                )
            )
    return EvaluationSpec(
        name=f"v2-output-{case.case_id}",
        trajectory=TrajectoryExpectation(
            counts=counts,
            sequence=sequence,
            arguments=arguments,
        ),
    )


def evaluate_output_only(case: CaseSpec, root: Path) -> tuple[Verdict, dict[str, Any]]:
    paths = _case_paths(root, case)
    spec = build_output_spec(case)
    serialized_spec = _jsonable(spec)
    try:
        report = evaluate_bundle(paths["candidate_trace"], spec)
        details = {
            "report": _jsonable(report),
            "spec": serialized_spec,
            "trace_path": _relative(paths["candidate_trace"], root),
        }
        return (
            Verdict.PASS if report.passed else Verdict.FAIL,
            details,
        )
    except Exception as exc:
        return Verdict.FAIL, {
            "error_type": type(exc).__name__,
            "error_message": str(exc),
            "spec": serialized_spec,
            "trace_path": _relative(paths["candidate_trace"], root),
        }


def _replay_summary(session: ReplaySession | None) -> dict[str, Any] | None:
    if session is None:
        return None
    summary = session.summary
    return {
        "mode": summary.mode,
        "matched": [item.label for item in summary.matched],
        "matched_count": len(summary.matched),
        "remaining": list(summary.remaining),
        "total": summary.total,
        "diverged_at": summary.diverged_at,
        "hybrid": summary.hybrid,
        "evidence_status": summary.evidence_status,
        "evidence_error": summary.evidence_error,
    }


def evaluate_frozen_replay(
    case: CaseSpec, root: Path
) -> tuple[Verdict, dict[str, Any]]:
    paths = _case_paths(root, case)
    replay_root = root / ".runner" / case.case_id / "frozen"
    context = generator.ExecContext(
        db_path=replay_root / "state.sqlite",
        fs_root=replay_root / "fs",
    )
    generator.init_state(context)
    token = generator._CURRENT.set(context)
    session: ReplaySession | None = None
    error_type: str | None = None
    error_message: str | None = None
    try:
        with ReplaySession.from_trace(
            paths["baseline_trace"], mode="frozen", comparison="strict"
        ) as replay:
            session = replay
            for call in case.candidate_calls:
                generator.TOOLS[call.tool](**dict(call.args))
            replay.verify_complete()
    except Exception as exc:
        error_type = type(exc).__name__
        error_message = str(exc)
    finally:
        generator._CURRENT.reset(token)

    summary = _replay_summary(session)
    diverged = summary is not None and summary["diverged_at"] is not None
    verdict = Verdict.FAIL if error_type is not None or diverged else Verdict.PASS
    return verdict, {
        "mode": "frozen",
        "comparison": "strict",
        "summary": summary,
        "error_type": error_type,
        "error_message": error_message,
        "baseline_trace": _relative(paths["baseline_trace"], root),
    }


def evaluate_dependency_aware(
    case: CaseSpec, root: Path
) -> tuple[Verdict, dict[str, Any]]:
    paths = _case_paths(root, case)
    try:
        result = compare_traces_dependency_aware(
            paths["baseline_trace"],
            paths["candidate_trace"],
        )
        return STATUS_TO_VERDICT[result.status.value], {
            "status": result.status.value,
            "result": _jsonable(result),
            "baseline_trace": _relative(paths["baseline_trace"], root),
            "candidate_trace": _relative(paths["candidate_trace"], root),
        }
    except Exception as exc:
        return Verdict.FAIL, {
            "error_type": type(exc).__name__,
            "error_message": str(exc),
            "baseline_trace": _relative(paths["baseline_trace"], root),
            "candidate_trace": _relative(paths["candidate_trace"], root),
        }


def _read_actual_filesystem(root: Path) -> dict[str, str]:
    files: dict[str, str] = {}
    if not root.exists():
        return files
    for path in sorted(root.rglob("*")):
        if path.is_file():
            relative = "/" + path.relative_to(root).as_posix()
            files[relative] = path.read_text(encoding="utf-8")
    return files


def _flatten_state(
    prefix: str,
    value: Any,
    output: dict[str, tuple[bool, Any]],
) -> None:
    if isinstance(value, Mapping):
        for key, item in value.items():
            _flatten_state(f"{prefix}.{key}", item, output)
        return
    if isinstance(value, list):
        for index, item in enumerate(value):
            _flatten_state(f"{prefix}[{index}]", item, output)
        return
    output[prefix] = (True, _jsonable(value))


def _state_differences(
    actual: Mapping[str, Any], expected: Mapping[str, Any]
) -> list[dict[str, Any]]:
    actual_flat: dict[str, tuple[bool, Any]] = {}
    expected_flat: dict[str, tuple[bool, Any]] = {}
    for domain in sorted(set(actual) | set(expected)):
        _flatten_state(domain, actual.get(domain), actual_flat)
        _flatten_state(domain, expected.get(domain), expected_flat)

    differences: list[dict[str, Any]] = []
    for path in sorted(set(actual_flat) | set(expected_flat)):
        actual_leaf = actual_flat.get(path)
        expected_leaf = expected_flat.get(path)
        if actual_leaf == expected_leaf:
            continue
        differences.append(
            {
                "path": path,
                "expected_present": expected_leaf is not None,
                "actual_present": actual_leaf is not None,
                "expected": None if expected_leaf is None else expected_leaf[1],
                "actual": None if actual_leaf is None else actual_leaf[1],
            }
        )
    return differences


def evaluate_external_state(
    case: CaseSpec, root: Path
) -> tuple[Verdict, dict[str, Any]]:
    paths = _case_paths(root, case)
    try:
        baseline_snapshot = simulate(list(case.baseline_calls)).state.snapshot()
        baseline_files = baseline_snapshot["files"]
        if not isinstance(baseline_files, dict):
            raise ValueError("baseline file state is not an object")
        expected_state: dict[str, Any] = dict(baseline_snapshot)
        expected_state["filesystem"] = dict(baseline_files)

        actual_state: dict[str, Any] = dict(read_sqlite_state(paths["candidate_db"]))
        actual_state["filesystem"] = _read_actual_filesystem(paths["candidate_fs"])
        differences = _state_differences(actual_state, expected_state)
        verdict = Verdict.FAIL if differences else Verdict.PASS
        return verdict, {
            "expected_state": expected_state,
            "actual_state": actual_state,
            "differences": differences,
            "verdict_basis": (
                "direct SQLite SELECT and filesystem walk compared with "
                "V2.2 oracle simulation of the baseline call sequence"
            ),
            "sources": {
                "database": _relative(paths["candidate_db"], root),
                "filesystem": _relative(paths["candidate_fs"], root),
            },
        }
    except Exception as exc:
        return Verdict.UNCERTAIN, {
            "error_type": type(exc).__name__,
            "error_message": str(exc),
            "verdict_basis": "external-state assertion could not be computed",
        }


EVALUATORS: dict[str, Callable[[CaseSpec, Path], tuple[Verdict, dict[str, Any]]]] = {
    "output-only": evaluate_output_only,
    "frozen-replay": evaluate_frozen_replay,
    "dependency-aware": evaluate_dependency_aware,
    "external-state": evaluate_external_state,
}


def evaluate_all(out_root: Path, cases: tuple[CaseSpec, ...] = CASES) -> dict[str, Any]:
    root = out_root.resolve()
    manifest = generator.generate_all_cases(root, cases)
    case_manifests = {item["case_id"]: item for item in manifest["cases"]}

    observations: list[Observation] = []
    case_records: list[dict[str, Any]] = []
    for case in cases:
        case_manifest = case_manifests[case.case_id]
        trace_hashes = {
            "baseline": dict(case_manifest["baseline"]["trace_hashes"]),
            "candidate": dict(case_manifest["candidate"]["trace_hashes"]),
        }
        artifact_paths = {
            "case_manifest": _relative(
                root / case.case_id / "case_manifest.json", root
            ),
            "baseline_trace": _relative(case_manifest["baseline"]["trace_path"], root),
            "candidate_trace": _relative(
                case_manifest["candidate"]["trace_path"], root
            ),
            "baseline_state_snapshot": _relative(
                case_manifest["baseline"]["state_snapshot_path"], root
            ),
            "candidate_state_snapshot": _relative(
                case_manifest["candidate"]["state_snapshot_path"], root
            ),
        }
        case_records.append(
            {
                "case_id": case.case_id,
                "class_id": case.class_id,
                "split": case.split,
                "spec": _jsonable(case),
                "artifacts": {
                    "trace_hashes": trace_hashes,
                    "paths": artifact_paths,
                },
            }
        )

        for approach in APPROACHES:
            actual, details = EVALUATORS[approach](case, root)
            expected = case.expected[APPROACH_KEY[approach]]
            observations.append(
                Observation(
                    case_id=case.case_id,
                    class_id=case.class_id,
                    split=case.split,
                    approach=approach,
                    semantic=case.semantic.value,
                    expected_verdict=expected.value,
                    actual_verdict=actual.value,
                    details=details,
                    trace_hashes=trace_hashes,
                    artifact_paths=artifact_paths,
                )
            )

    metrics = compute_metrics(
        [observation.to_metric_observation() for observation in observations]
    )
    return {
        "schema": RESULTS_SCHEMA,
        "runner_version": RUNNER_VERSION,
        "generated_at": datetime.now(UTC).isoformat(),
        "generator": {
            "version": generator.GENERATOR_VERSION,
            "seed": generator.GENERATOR_SEED,
            "generated_at": manifest["generated_at"],
            "cases_sha256": manifest["cases_sha256"],
            "case_count": manifest["case_count"],
        },
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "stepfork_version": STEPFORK_VERSION,
        },
        "scope": {
            "split": "DEV_VISIBLE_ONLY",
            "held_out": False,
            "case_count": len(cases),
            "observation_count": len(observations),
        },
        "cases": case_records,
        "observations": [_jsonable(asdict(item)) for item in observations],
        "metrics": metrics,
    }


def _stable_output_details(details: Mapping[str, Any]) -> dict[str, Any]:
    report = details.get("report")
    spec = details.get("spec")
    report = report if isinstance(report, Mapping) else {}
    spec = spec if isinstance(spec, Mapping) else {}
    report_keys = (
        "passed",
        "score",
        "total",
        "passed_count",
        "failed_count",
        "error_count",
        "skipped_count",
    )
    return {
        "report": {key: report.get(key) for key in report_keys},
        "spec": {
            "name": spec.get("name"),
            "trajectory": spec.get("trajectory"),
        },
        "error_type": details.get("error_type"),
        "error_message": details.get("error_message"),
    }


def _stable_dependency_details(details: Mapping[str, Any]) -> dict[str, Any]:
    result = details.get("result")
    result = result if isinstance(result, Mapping) else {}
    return {
        "status": details.get("status"),
        "equivalent": result.get("equivalent"),
        "baseline_calls": result.get("baseline_calls"),
        "candidate_calls": result.get("candidate_calls"),
        "list_counts": {
            key: len(result.get(key, [])) for key in DEPENDENCY_LIST_COUNT_FIELDS
        },
        "string_lists": {
            key: [
                EVENT_ID_PATTERN.sub("evt_<hash>", item)
                for item in result.get(key, [])
                if isinstance(item, str)
            ]
            for key in DEPENDENCY_STRING_LIST_FIELDS
        },
        "error_type": details.get("error_type"),
        "error_message": details.get("error_message"),
    }


def _stable_details(observation: Observation) -> dict[str, Any]:
    details = observation.details
    if observation.approach == "output-only":
        return _stable_output_details(details)
    if observation.approach == "frozen-replay":
        return {
            "mode": details.get("mode"),
            "comparison": details.get("comparison"),
            "summary": details.get("summary"),
            "error_type": details.get("error_type"),
            "error_message": details.get("error_message"),
        }
    if observation.approach == "dependency-aware":
        return _stable_dependency_details(details)
    return {
        "expected_state": details.get("expected_state"),
        "actual_state": details.get("actual_state"),
        "differences": details.get("differences"),
        "verdict_basis": details.get("verdict_basis"),
        "error_type": details.get("error_type"),
        "error_message": details.get("error_message"),
    }


def _normalized_observation(observation: Observation) -> dict[str, Any]:
    return {
        "case_id": observation.case_id,
        "class_id": observation.class_id,
        "split": observation.split,
        "approach": observation.approach,
        "semantic": observation.semantic,
        "expected_verdict": observation.expected_verdict,
        "actual_verdict": observation.actual_verdict,
        "details": _stable_details(observation),
    }


def _stable_observation_digest(observations: Sequence[Mapping[str, Any]]) -> str:
    payload = json.dumps(observations, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _trace_hash_digest(result: Mapping[str, Any]) -> dict[str, Any]:
    return {
        str(case["case_id"]): case["artifacts"]["trace_hashes"]
        for case in result["cases"]
    }


def run_evaluation_with_determinism(
    cases: tuple[CaseSpec, ...] = CASES,
) -> dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="stepfork-v2-evaluation-") as temp:
        run1 = evaluate_all(Path(temp) / "run-1", cases)
        run2 = evaluate_all(Path(temp) / "run-2", cases)

    observations1 = [observation for observation in run1["observations"]]
    observations2 = [observation for observation in run2["observations"]]
    normalized1 = [
        _normalized_observation(
            Observation(
                case_id=str(item["case_id"]),
                class_id=int(item["class_id"]),
                split=str(item["split"]),
                approach=str(item["approach"]),
                semantic=str(item["semantic"]),
                expected_verdict=str(item["expected_verdict"]),
                actual_verdict=str(item["actual_verdict"]),
                details=item["details"],
                trace_hashes=item["trace_hashes"],
                artifact_paths=item["artifact_paths"],
            )
        )
        for item in observations1
    ]
    normalized2 = [
        _normalized_observation(
            Observation(
                case_id=str(item["case_id"]),
                class_id=int(item["class_id"]),
                split=str(item["split"]),
                approach=str(item["approach"]),
                semantic=str(item["semantic"]),
                expected_verdict=str(item["expected_verdict"]),
                actual_verdict=str(item["actual_verdict"]),
                details=item["details"],
                trace_hashes=item["trace_hashes"],
                artifact_paths=item["artifact_paths"],
            )
        )
        for item in observations2
    ]
    mismatches = [
        {"index": index, "run_1": first, "run_2": second}
        for index, (first, second) in enumerate(
            zip(normalized1, normalized2, strict=True)
        )
        if first != second
    ]

    run1["determinism"] = {
        "verified": not mismatches,
        "run_count": 2,
        "observation_count": len(normalized1),
        "compared_fields": [
            "case_id",
            "class_id",
            "split",
            "approach",
            "semantic",
            "expected_verdict",
            "actual_verdict",
            "stable_details",
        ],
        "excluded_volatile_fields": [
            "generated_at",
            "trace_hashes",
            "artifact_paths",
            "artifact_run_ids",
            "artifact_timestamps",
        ],
        "mismatch_count": len(mismatches),
        "stable_observation_sha256": [
            _stable_observation_digest(normalized1),
            _stable_observation_digest(normalized2),
        ],
        "mismatches": mismatches,
        "runs": [
            {
                "generated_at": run1["generated_at"],
                "cases_sha256": run1["generator"]["cases_sha256"],
                "trace_hashes": _trace_hash_digest(run1),
            },
            {
                "generated_at": run2["generated_at"],
                "cases_sha256": run2["generator"]["cases_sha256"],
                "trace_hashes": _trace_hash_digest(run2),
            },
        ],
    }
    return run1


def write_results(
    output: Path = DEFAULT_RESULTS_PATH,
    cases: tuple[CaseSpec, ...] = CASES,
) -> dict[str, Any]:
    result = run_evaluation_with_determinism(cases)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(result, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_RESULTS_PATH,
        help="path for the raw V2.4 evaluation JSON",
    )
    args = parser.parse_args()
    result = write_results(args.output)
    metrics = result["metrics"]
    print(
        f"wrote {args.output}: "
        f"{result['scope']['observation_count']} observations, "
        f"{metrics['mismatch_count']} expectation mismatches, "
        f"determinism={result['determinism']['verified']}"
    )


if __name__ == "__main__":
    main()
