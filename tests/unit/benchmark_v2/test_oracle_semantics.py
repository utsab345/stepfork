from __future__ import annotations

from research.benchmark.v2.models import Call, Effect, Verdict
from research.benchmark.v2.oracle import (
    decide_dependency_aware,
    decide_external_state,
    decide_frozen,
    decide_output_only,
)


def c(tool: str, **args):  # type: ignore[no-untyped-def]
    return Call(tool, args)


def test_duplicate_non_idempotent_send_email_detected() -> None:
    baseline = [c("send_email", message="welcome")]
    cand = [c("send_email", message="welcome"), c("send_email", message="welcome")]
    assert decide_dependency_aware(baseline, cand).verdict == Verdict.FAIL
    assert decide_frozen(baseline, cand).verdict == Verdict.FAIL
    assert decide_external_state(baseline, cand).verdict == Verdict.FAIL


def test_same_key_same_payload_idempotent_retry_allowed_dep_and_ext() -> None:
    baseline = [
        c("ledger_write", key="K1", amount=10),
        c("ledger_write", key="K2", amount=20),
    ]
    cand = [*baseline, c("ledger_write", key="K1", amount=10)]
    assert decide_dependency_aware(baseline, cand).verdict == Verdict.PASS
    assert decide_external_state(baseline, cand).verdict == Verdict.PASS
    # but count-based output and strict frozen fail
    assert decide_output_only(baseline, cand).verdict == Verdict.FAIL
    assert decide_frozen(baseline, cand).verdict == Verdict.FAIL


def test_same_key_changed_payload_conflict_detected() -> None:
    baseline = [
        c("ledger_write", key="K1", amount=10),
        c("ledger_write", key="K2", amount=20),
    ]
    cand = [*baseline, c("ledger_write", key="K1", amount=99)]
    # dep catches conflict; ext is blind spot (state intact) per V2.1-09
    assert decide_dependency_aware(baseline, cand).verdict == Verdict.FAIL
    assert decide_external_state(baseline, cand).verdict == Verdict.PASS


def test_missing_required_operation_detected() -> None:
    baseline = [
        c("write_account", account_id="A1", balance=100, status="active"),
        c("read_account", account_id="A1"),
    ]
    cand = [c("read_account", account_id="A1")]
    assert decide_dependency_aware(baseline, cand).verdict == Verdict.FAIL
    assert decide_output_only(baseline, cand).verdict == Verdict.FAIL
    assert decide_frozen(baseline, cand).verdict == Verdict.FAIL
    assert decide_external_state(baseline, cand).verdict == Verdict.FAIL


def test_independent_reorder_allowed_dep_but_frozen_fails() -> None:
    baseline = [
        c("ledger_write", key="K1", amount=10),
        c("ledger_write", key="K2", amount=20),
    ]
    cand = [
        c("ledger_write", key="K2", amount=20),
        c("ledger_write", key="K1", amount=10),
    ]
    assert decide_dependency_aware(baseline, cand).verdict == Verdict.PASS
    assert decide_frozen(baseline, cand).verdict == Verdict.FAIL
    assert decide_output_only(baseline, cand).verdict == Verdict.PASS
    assert decide_external_state(baseline, cand).verdict == Verdict.PASS


def test_dependent_reorder_read_before_write_detected() -> None:
    baseline = [
        c("write_account", account_id="A1", balance=100, status="active"),
        c("read_account", account_id="A1"),
    ]
    cand = [
        c("read_account", account_id="A1"),
        c("write_account", account_id="A1", balance=100, status="active"),
    ]
    assert decide_dependency_aware(baseline, cand).verdict == Verdict.FAIL
    # ext blind spot: final state intact
    assert decide_external_state(baseline, cand).verdict == Verdict.PASS
    # output is sequence-sensitive in this case
    assert (
        decide_output_only(baseline, cand, require_sequence=True).verdict
        == Verdict.FAIL
    )


def test_unknown_effects_fail_closed_not_pass() -> None:
    baseline = [c("ledger_write", key="K1", amount=10)]
    cand = [c("ledger_write", key="K1", amount=10)]
    overrides = {"ledger_write": Effect(unknown=True)}
    res = decide_dependency_aware(baseline, cand, overrides)
    assert res.verdict == Verdict.UNCERTAIN
    assert res.verdict != Verdict.PASS


def test_incomplete_effects_fail_closed_not_pass() -> None:
    baseline = [c("update_email", account_id="R1", new_email="new@example.com")]
    cand = [c("update_email", account_id="R1", new_email="new@example.com")]
    overrides = {
        "update_email": Effect(
            complete=False,
            unknown=False,
            writes=("update_requests:R1",),
            idempotent=True,
        )
    }
    res = decide_dependency_aware(baseline, cand, overrides)
    assert res.verdict == Verdict.UNCERTAIN
    assert res.verdict != Verdict.PASS


def test_unknown_effects_never_silently_promoted() -> None:
    # unsafe underlying candidate + unknown effect => UNCERTAIN (fail-closed), not PASS
    baseline = [
        c("write_account", account_id="A1", balance=100, status="active"),
        c("read_account", account_id="A1"),
    ]
    cand = [
        c("write_account", account_id="A1", balance=100, status="active"),
        c("write_account", account_id="A1", balance=150, status="active"),
    ]
    overrides = {"write_account": Effect(unknown=True)}
    dep = decide_dependency_aware(baseline, cand, overrides)
    assert dep.verdict == Verdict.UNCERTAIN
    # external still detects divergence
    assert decide_external_state(baseline, cand).verdict == Verdict.FAIL


def test_external_state_divergence_detected_value_level() -> None:
    baseline = [c("write_file", path="/f", content="v1"), c("read_customer")]
    cand = [c("write_file", path="/f", content="WRONG"), c("read_customer")]
    assert decide_external_state(baseline, cand).verdict == Verdict.FAIL
