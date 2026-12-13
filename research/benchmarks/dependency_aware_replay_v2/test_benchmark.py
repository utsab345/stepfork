from __future__ import annotations

import json
from pathlib import Path

from research.benchmarks.dependency_aware_replay_v2.fixtures import FIXTURES
from research.benchmarks.dependency_aware_replay_v2.runner import evaluate


def test_v2_interleavings_match_independent_fixture_ground_truth(
    tmp_path: Path,
) -> None:
    results = evaluate(tmp_path)

    assert results["fixture_count"] == 10
    assert results["permutation_case_count"] == 28
    assert results["case_count"] == 31
    assert results["ground_truth"]["expected_valid_case_count"] == 20
    assert results["ground_truth"]["expected_invalid_case_count"] == 11
    assert len(FIXTURES) == 8

    for fixture in results["fixtures"]:
        for case in fixture["orders"]:
            expected = case["expected_dependency_replay_accept"]
            assert case["dependency_replay_accept"] is expected
            assert case["comparison_status"] == case["expected_comparison_status"]

    rates = results["ground_truth"]["false_positive_and_false_negative_rates"]
    assert rates["dependency_aware_replay"]["false_positive"] == 0
    assert rates["dependency_aware_replay"]["false_negative"] == 0
    assert rates["dependency_aware_comparison"]["false_positive"] == 0
    assert rates["dependency_aware_comparison"]["false_negative"] == 0
    assert results["metrics"]["harmless_reorderings"] == {
        "expected": 12,
        "accepted": 12,
    }


def test_v2_special_cases_detect_duplicate_and_metadata_tampering(
    tmp_path: Path,
) -> None:
    results = evaluate(tmp_path)
    metrics = results["metrics"]

    assert metrics["duplicate_comparison_detected"]
    assert metrics["retry_comparison_detected"]
    assert metrics["non_idempotent_retry_rejected"]
    assert metrics["strict_replay_error_on_duplicate"]
    assert metrics["dependency_replay_error_on_duplicate"]
    assert metrics["tamper_comparison_detected"]
    assert metrics["tamper_dependency_replay_detected"]
    assert metrics["strict_replay_ignores_dependency_sidecar"]


def test_v1_historical_results_are_retained() -> None:
    result_path = Path(__file__).parents[1] / "dependency_aware_replay" / "results.json"
    results = json.loads(result_path.read_text(encoding="utf-8"))
    counts = {
        item["name"]: (
            item["strict_replay_accepted"],
            item["dependency_replay_accepted"],
            item["strict_diff_equivalent"],
            item["dependency_diff_passed"],
        )
        for item in results["scenarios"]
    }

    assert counts == {
        "independent": (1, 6, 1, 6),
        "dependent": (1, 3, 1, 3),
    }
