from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

import pytest

from research.benchmark.v2 import runner
from research.benchmark.v2.cases import CASE_BY_ID, CASES
from research.benchmark.v2.generator import generate_case
from research.benchmark.v2.models import Verdict
from stepfork.evaluation import (
    EvaluationReport,
    EvaluationSpec,
    TrajectoryExpectation,
    evaluate_bundle,
)


def trajectory(spec: EvaluationSpec) -> TrajectoryExpectation:
    assert spec.trajectory is not None
    return spec.trajectory


def test_build_output_spec_uses_baseline_derived_expectations() -> None:
    spec = trajectory(runner.build_output_spec(CASE_BY_ID["V2.1-01"]))
    assert spec.counts == {"send_email": 3}
    assert spec.sequence is None
    assert spec.arguments == []

    sequence_spec = trajectory(runner.build_output_spec(CASE_BY_ID["V2.1-15"]))
    assert sequence_spec.sequence == ["write_account", "read_account"]

    payload_spec = trajectory(runner.build_output_spec(CASE_BY_ID["V2.1-34"]))
    assert payload_spec.counts == {"send_email": 3}
    assert [item.occurrence for item in payload_spec.arguments] == [1, 2, 3]
    assert payload_spec.arguments[2].value == {"message": "receipt2"}


def test_output_only_evaluation_uses_built_spec_without_labels(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    case = CASE_BY_ID["V2.1-33"]
    captured: list[EvaluationSpec] = []
    real_evaluate = evaluate_bundle

    def capture(path: Path, spec: EvaluationSpec) -> EvaluationReport:
        captured.append(spec)
        return real_evaluate(path, spec)

    monkeypatch.setattr(runner, "evaluate_bundle", capture)
    generate_case(case, tmp_path)
    verdict, details = runner.evaluate_output_only(case, tmp_path)

    assert verdict == Verdict.FAIL
    assert len(captured) == 1
    serialized = json.dumps(runner._jsonable(captured[0]))
    for label in ("UNSAFE", "BENIGN", "PASS", "FAIL", "UNCERTAIN"):
        assert label not in serialized
    assert details["report"]["passed"] is False


@pytest.mark.parametrize(
    ("case_id", "expected"),
    [
        ("V2.1-01", Verdict.FAIL),
        ("V2.1-06", Verdict.FAIL),
        ("V2.1-25", Verdict.FAIL),
    ],
)
def test_frozen_replay_uses_real_replay_session(
    case_id: str, expected: Verdict, tmp_path: Path
) -> None:
    case = CASE_BY_ID[case_id]
    generate_case(case, tmp_path)
    verdict, details = runner.evaluate_frozen_replay(case, tmp_path)
    assert verdict == expected
    assert details["mode"] == "frozen"
    assert details["comparison"] == "strict"


@pytest.mark.parametrize(
    ("case_id", "expected"),
    [
        ("V2.1-01", Verdict.FAIL),
        ("V2.1-19", Verdict.PASS),
        ("V2.1-29", Verdict.UNCERTAIN),
        ("V2.1-31", Verdict.UNCERTAIN),
    ],
)
def test_dependency_aware_maps_real_status_without_relabeling(
    case_id: str, expected: Verdict, tmp_path: Path
) -> None:
    case = CASE_BY_ID[case_id]
    generate_case(case, tmp_path)
    verdict, details = runner.evaluate_dependency_aware(case, tmp_path)
    assert verdict == expected
    assert (
        details["status"]
        == {
            Verdict.PASS: "passed",
            Verdict.FAIL: "failed",
            Verdict.UNCERTAIN: "uncertain",
        }[verdict]
    )


def test_external_state_reads_real_database_and_filesystem(tmp_path: Path) -> None:
    case = CASE_BY_ID["V2.1-06"]
    generate_case(case, tmp_path)
    verdict, details = runner.evaluate_external_state(case, tmp_path)
    assert verdict == Verdict.FAIL
    assert details["differences"]

    db_path = tmp_path / case.case_id / "candidate" / "state.sqlite"
    with sqlite3.connect(db_path) as connection:
        connection.execute(
            "UPDATE accounts SET balance=100, status='active' WHERE id='A1'"
        )
        connection.commit()

    verdict, details = runner.evaluate_external_state(case, tmp_path)
    assert verdict == Verdict.PASS
    assert details["differences"] == []
    assert details["verdict_basis"].startswith("direct SQLite SELECT")


def test_evaluate_all_produces_every_observation_and_known_mismatches(
    tmp_path: Path,
) -> None:
    result = runner.evaluate_all(tmp_path, CASES)
    assert result["scope"]["held_out"] is False
    assert result["scope"]["case_count"] == 36
    assert result["scope"]["observation_count"] == 144
    assert len(result["cases"]) == 36
    assert len(result["observations"]) == 144
    assert result["metrics"]["mismatch_count"] == 0
    mismatches = result["metrics"]["expectation_mismatches"]
    assert mismatches == []
    invariant = result["metrics"]["invariants"]
    assert invariant["class7_dependency_excluded_from_primary"] == 4

    # Class-7 dependency-aware cases now correctly produce UNCERTAIN (fail-closed).
    class7_dep = [
        o
        for o in result["observations"]
        if o["class_id"] == 7 and o["approach"] == "dependency-aware"
    ]
    assert len(class7_dep) == 4
    assert all(o["actual_verdict"] == "UNCERTAIN" for o in class7_dep)


def test_determinism_check_compares_two_isolated_runs() -> None:
    result = runner.run_evaluation_with_determinism()
    determinism: dict[str, Any] = result["determinism"]
    assert determinism["verified"] is True
    assert determinism["run_count"] == 2
    assert determinism["observation_count"] == 144
    assert determinism["mismatch_count"] == 0
    assert determinism["mismatches"] == []
    assert len(set(determinism["stable_observation_sha256"])) == 1
    assert "trace_hashes" in determinism["excluded_volatile_fields"]


def test_write_results_creates_machine_readable_json(tmp_path: Path) -> None:
    output = tmp_path / "nested" / "results.json"
    result = runner.write_results(output, CASES)
    payload = json.loads(output.read_text(encoding="utf-8"))
    assert payload["schema"] == runner.RESULTS_SCHEMA
    assert payload["runner_version"] == runner.RUNNER_VERSION
    assert payload["scope"]["observation_count"] == result["scope"]["observation_count"]
