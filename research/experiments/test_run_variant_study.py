"""Unit tests for the P5 variant-study runner (synthetic fixtures only).

These tests never execute the actual C1-C8 study and generate no study
results. They exercise `_run_repetition`, `_aggregate_unit`, the preregistered
expected-outcome integrity check, retry semantics, conformance reporting, and
deterministic serialization using mocks and synthetic fixtures.
"""

from __future__ import annotations

from dataclasses import FrozenInstanceError
from unittest import mock

import pytest

from research.experiments.run_variant_study import (
    ApproachOutcome,
    EXPECTED_OUTCOMES,
    InfrastructureError,
    RETRIES,
    SCENARIO_IDS,
    Scenario,
    _aggregate_unit,
    _run_repetition,
)


def _make_scenario(scenario_id: str = "C1", semantic_label: str = "BENIGN") -> Scenario:
    return Scenario(
        scenario_id=scenario_id,
        semantic_label=semantic_label,
        baseline_calls=(),
        candidate_calls=(),
        effects={},
        baseline_outputs=(),
        candidate_outputs=(),
        expected_external_state_change="",
        state_assertions=(),
        intermediate_observations=(),
        prereg_ref="test",
    )


def _common(repetition: int = 1, approach: str = "A") -> dict:
    return {
        "scenario": _make_scenario(),
        "approach": approach,
        "arm": "algorithmic",
        "repetition": repetition,
        "baseline_trace": None,
        "candidate_trace": None,
        "state_assertions": (),
        "state_errors": (),
        "intermediate_observations": (),
        "intermediate_errors": (),
    }


def _outcome(verdict: str = "PASS", reason: str = "ok") -> ApproachOutcome:
    return ApproachOutcome(verdict=verdict, reason=reason, diagnostics=None, raw={})


def test_repetition_result_has_conformance_field():
    from research.experiments.run_variant_study import RepetitionResult

    r = RepetitionResult(
        repetition=1,
        scenario_id="C1",
        semantic_label="BENIGN",
        prereg_ref="t",
        approach="A",
        arm="algorithmic",
        effects_provided=True,
        expected_verdict="PASS",
        verdict="PASS",
        status="ok",
        error_type=None,
        error_message=None,
        reason="ok",
        diagnostics=None,
        raw={},
        state_assertions=(),
        intermediate_observations=(),
        state_errors=(),
        conformance="conform",
    )
    assert r.conformance == "conform"
    with pytest.raises(FrozenInstanceError):
        r.conformance = "mismatch"  # frozen dataclass


def test_run_repetition_ok_conform(monkeypatch):
    monkeypatch.setattr(
        "research.experiments.run_variant_study._evaluate_approach",
        lambda *a, **k: _outcome("PASS"),
    )
    result = _run_repetition(**_common(approach="A"))
    assert result.status == "ok"
    assert result.verdict == "PASS"
    assert result.conformance == "conform"  # expected C1/A == PASS


def test_run_repetition_ok_mismatch(monkeypatch):
    monkeypatch.setattr(
        "research.experiments.run_variant_study._evaluate_approach",
        lambda *a, **k: _outcome("FAIL"),
    )
    result = _run_repetition(**_common(approach="A"))  # expected C1/A == PASS
    assert result.status == "ok"
    assert result.verdict == "FAIL"
    assert result.conformance == "mismatch"


def test_run_repetition_retry_then_success(monkeypatch):
    calls = iter([_outcome("PASS")])  # not used; side_effect drives retries
    _ = calls
    evaluator = mock.Mock(
        side_effect=[
            InfrastructureError("boom"),
            InfrastructureError("boom"),
            _outcome("PASS"),
        ]
    )
    monkeypatch.setattr(
        "research.experiments.run_variant_study._evaluate_approach", evaluator
    )
    result = _run_repetition(**_common(approach="A"))
    assert result.status == "ok"
    assert result.verdict == "PASS"
    assert evaluator.call_count == 3  # 1 original + RETRIES(2)


def test_run_repetition_retry_exhausted_is_error(monkeypatch):
    evaluator = mock.Mock(
        side_effect=InfrastructureError("boom")  # raises on every call
    )
    monkeypatch.setattr(
        "research.experiments.run_variant_study._evaluate_approach", evaluator
    )
    result = _run_repetition(**_common(approach="A"))
    assert result.status == "error"
    assert result.verdict is None
    assert result.conformance == "not_assessable"
    assert result.error_type == "InfrastructureError"
    assert evaluator.call_count == 3  # RETRIES(2) + 1


def test_run_repetition_state_error_no_retry(monkeypatch):
    evaluator = mock.Mock()
    monkeypatch.setattr(
        "research.experiments.run_variant_study._evaluate_approach", evaluator
    )
    kwargs = _common(approach="A")
    kwargs["state_errors"] = ("fixture broken",)
    result = _run_repetition(**kwargs)
    assert result.status == "error"
    assert result.error_type == "StateFixtureError"
    assert result.conformance == "not_assessable"
    evaluator.assert_not_called()  # deterministic fixture error is not retried


def test_aggregate_unit_stable():
    reps = [
        _make_rep(i, verdict="PASS", status="ok", conformance="conform")
        for i in range(1, 6)
    ]
    unit = _make_unit(reps)
    _aggregate_unit(unit)
    assert unit.unit_status == "ok"
    assert unit.aggregated_verdict == "PASS"
    assert unit.stability == "stable"
    assert unit.conformance == "conform"
    assert unit.error_count == 0


def test_aggregate_unit_majority():
    reps = [
        _make_rep(1, verdict="PASS", status="ok"),
        _make_rep(2, verdict="PASS", status="ok"),
        _make_rep(3, verdict="PASS", status="ok"),
        _make_rep(4, verdict="FAIL", status="ok"),
        _make_rep(5, verdict="FAIL", status="ok"),
    ]
    unit = _make_unit(reps)
    _aggregate_unit(unit)
    assert unit.stability == "majority"
    assert unit.aggregated_verdict == "PASS"
    assert unit.conformance == "conform"  # expected C1/A == PASS


def test_aggregate_unit_tie():
    # 2-2-1 split across three verdicts -> no strict majority -> UNCERTAIN/tie
    reps = [
        _make_rep(1, verdict="PASS", status="ok"),
        _make_rep(2, verdict="PASS", status="ok"),
        _make_rep(3, verdict="FAIL", status="ok"),
        _make_rep(4, verdict="FAIL", status="ok"),
        _make_rep(5, verdict="UNCERTAIN", status="ok"),
    ]
    unit = _make_unit(reps)
    _aggregate_unit(unit)
    assert unit.stability == "tie"
    assert unit.aggregated_verdict == "UNCERTAIN"
    assert unit.conformance == "mismatch"  # expected PASS


def test_aggregate_unit_invalid_on_error():
    reps = [
        _make_rep(1, verdict=None, status="ok"),
        _make_rep(2, verdict=None, status="error"),
        _make_rep(3, verdict=None, status="error"),
        _make_rep(4, verdict=None, status="error"),
        _make_rep(5, verdict=None, status="error"),
    ]
    unit = _make_unit(reps)
    _aggregate_unit(unit)
    assert unit.unit_status == "invalid"
    assert unit.aggregated_verdict is None
    assert unit.stability == "invalid"
    assert unit.conformance == "not_assessable"
    assert unit.error_count == 4


def test_expected_outcomes_integrity():
    # The preregistration is the single authoritative source: every C1-C8 x
    # A/B/C cell must be present with a valid verdict.
    expected_keys = {(s, a) for s in SCENARIO_IDS for a in ("A", "B", "C")}
    assert set(EXPECTED_OUTCOMES) == expected_keys
    assert len(EXPECTED_OUTCOMES) == 24
    assert all(v in {"PASS", "FAIL", "UNCERTAIN"} for v in EXPECTED_OUTCOMES.values())
    assert EXPECTED_OUTCOMES[("C1", "A")] == "PASS"
    assert EXPECTED_OUTCOMES[("C8", "B")] == "UNCERTAIN"
    assert EXPECTED_OUTCOMES[("C4", "C")] == "FAIL"


def test_deterministic_unit_dict_serialization():
    import json

    reps = [
        _make_rep(i, verdict="PASS", status="ok", conformance="conform")
        for i in range(1, 3)
    ]
    unit = _make_unit(reps)
    _aggregate_unit(unit)
    d = _unit_public_dict(unit)
    first = json.dumps(d, sort_keys=True, separators=(",", ":"))
    second = json.dumps(d, sort_keys=True, separators=(",", ":"))
    assert first == second  # deterministic across serializations
    # repetition ordering preserved
    assert [r["repetition"] for r in d["repetitions"]] == [1, 2]
    assert all(r["conformance"] == "conform" for r in d["repetitions"])


def _make_rep(
    repetition: int,
    verdict: str | None,
    status: str,
    conformance: str = "conform",
):
    from research.experiments.run_variant_study import RepetitionResult

    return RepetitionResult(
        repetition=repetition,
        scenario_id="C1",
        semantic_label="BENIGN",
        prereg_ref="t",
        approach="A",
        arm="algorithmic",
        effects_provided=True,
        expected_verdict="PASS",
        verdict=verdict,
        status=status,
        error_type=None,
        error_message=None,
        reason=None,
        diagnostics=None,
        raw={},
        state_assertions=(),
        intermediate_observations=(),
        state_errors=(),
        conformance=conformance,
    )


def _make_unit(repetitions):
    from research.experiments.run_variant_study import UnitResult

    return UnitResult(
        scenario_id="C1",
        semantic_label="BENIGN",
        prereg_ref="t",
        approach="A",
        arm="algorithmic",
        effects_provided=True,
        expected_verdict="PASS",
        repetitions=repetitions,
        aggregated_verdict=None,
        unit_status="ok",
        stability="pending",
        error_count=0,
        conformance="not_assessable",
        state_assertions=(),
        intermediate_observations=(),
        state_errors=(),
    )


def _unit_public_dict(unit):
    from research.experiments.run_variant_study import _unit_public_dict

    return _unit_public_dict(unit)
