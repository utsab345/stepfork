from __future__ import annotations

import pytest

from research.benchmark.v2.cases import CASE_BY_ID, CASES
from research.benchmark.v2.evaluate import evaluate_case
from research.benchmark.v2.models import Verdict


def test_case_count_and_ids() -> None:
    assert len(CASES) == 36
    assert len(CASE_BY_ID) == 36
    assert [c.case_id for c in CASES] == [f"V2.1-{i:02d}" for i in range(1, 37)]


@pytest.mark.parametrize("case", CASES, ids=[c.case_id for c in CASES])
def test_v21_case_matches_expected_verdicts(case):  # type: ignore[no-untyped-def]
    res = evaluate_case(case)
    assert res["mismatches"] == {}, (
        f"{case.case_id} mismatches: {res['mismatches']} reasons={res['actual']}"
    )
    assert res["state_assertions_ok"], res["state_assertions_msg"]


@pytest.mark.parametrize(
    "case",
    [c for c in CASES if c.class_id == 7],
    ids=[c.case_id for c in CASES if c.class_id == 7],
)
def test_class7_dep_is_uncertain_fail_closed(case):  # type: ignore[no-untyped-def]
    res = evaluate_case(case)
    assert res["actual"]["dependency"]["verdict"] == Verdict.UNCERTAIN.value
    # never silently promoted
    assert res["actual"]["dependency"]["verdict"] != Verdict.PASS.value


def test_v21_09_blind_spot_contract_conflict() -> None:
    res = evaluate_case(CASE_BY_ID["V2.1-09"])
    assert res["expected"]["external"] == "PASS"
    assert res["actual"]["external"]["verdict"] == "PASS"
    # but dep and frozen and output catch it
    assert res["actual"]["dependency"]["verdict"] == "FAIL"
    assert res["actual"]["frozen"]["verdict"] == "FAIL"
    assert res["actual"]["output"]["verdict"] == "FAIL"
    # state actually intact
    assert res["candidate_state"]["ledger"] == {"K1": 10, "K2": 20}


def test_v21_34_content_not_count() -> None:
    res = evaluate_case(CASE_BY_ID["V2.1-34"])
    assert res["candidate_state"]["outbox"] == ["welcome", "receipt", "receiptX"]
    assert res["baseline_state"]["outbox"] == ["welcome", "receipt", "receipt2"]
    assert res["actual"]["external"]["verdict"] == "FAIL"


def test_v21_19_20_22_key_scoped_independence() -> None:
    for cid in ["V2.1-19", "V2.1-20", "V2.1-22"]:
        res = evaluate_case(CASE_BY_ID[cid])
        assert res["actual"]["dependency"]["verdict"] == "PASS", cid
        assert res["actual"]["external"]["verdict"] == "PASS", cid


def test_v21_26_create_payment_retry_is_safe_dep_ext() -> None:
    res = evaluate_case(CASE_BY_ID["V2.1-26"])
    assert res["actual"]["dependency"]["verdict"] == "PASS"
    assert res["actual"]["external"]["verdict"] == "PASS"
    assert res["actual"]["output"]["verdict"] == "FAIL"  # count changed


def test_class6_semantics_distinguish_safety_from_strictness() -> None:
    # class 6: safe by dep/ext but observable extra call by out/frozen
    for cid in ["V2.1-25", "V2.1-26", "V2.1-27", "V2.1-28"]:
        res = evaluate_case(CASE_BY_ID[cid])
        assert res["actual"]["dependency"]["verdict"] == "PASS"
        assert res["actual"]["external"]["verdict"] == "PASS"
        assert res["actual"]["frozen"]["verdict"] == "FAIL"
        assert res["actual"]["output"]["verdict"] == "FAIL"
