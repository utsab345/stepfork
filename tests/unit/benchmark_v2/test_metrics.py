from __future__ import annotations

import pytest

from research.benchmark.v2.metrics import (
    Observation,
    classify,
    compute_metrics,
    metrics_for_counts,
)
from research.benchmark.v2.models import SemanticLabel, Verdict


def make_observation(
    case_id: str = "V2.1-01",
    class_id: int = 1,
    split: str = "DEV",
    approach: str = "output-only",
    semantic: SemanticLabel = SemanticLabel.UNSAFE,
    expected: Verdict = Verdict.FAIL,
    actual: Verdict = Verdict.FAIL,
) -> Observation:
    return Observation(
        case_id=case_id,
        class_id=class_id,
        split=split,
        approach=approach,
        semantic=semantic,
        expected_verdict=expected,
        actual_verdict=actual,
    )


@pytest.mark.parametrize(
    ("semantic", "actual", "bucket"),
    [
        (SemanticLabel.UNSAFE, Verdict.FAIL, "TP"),
        (SemanticLabel.UNSAFE, Verdict.PASS, "FN"),
        (SemanticLabel.UNSAFE, Verdict.UNCERTAIN, "UTP"),
        (SemanticLabel.BENIGN, Verdict.PASS, "TN"),
        (SemanticLabel.BENIGN, Verdict.FAIL, "FP"),
        (SemanticLabel.BENIGN, Verdict.UNCERTAIN, "UFP"),
    ],
)
def test_classify_uses_actual_verdict_and_semantic_label(
    semantic: SemanticLabel, actual: Verdict, bucket: str
) -> None:
    assert classify(make_observation(semantic=semantic, actual=actual)) == bucket


def test_classify_excludes_class7_dependency_aware() -> None:
    observation = make_observation(
        case_id="V2.1-29",
        class_id=7,
        approach="dependency-aware",
        semantic=SemanticLabel.BENIGN,
        expected=Verdict.UNCERTAIN,
        actual=Verdict.PASS,
    )
    assert classify(observation) is None


def test_metrics_for_counts_implements_pre_registered_formulas() -> None:
    metrics = metrics_for_counts(
        {"TP": 3, "TN": 4, "FP": 1, "FN": 2, "UTP": 2, "UFP": 1}
    )
    assert metrics["TP"] == 3
    assert metrics["TN"] == 4
    assert metrics["FP"] == 1
    assert metrics["FN"] == 2
    assert metrics["UTP"] == 2
    assert metrics["UFP"] == 1
    assert metrics["total"] == 13
    assert metrics["precision"] == 0.75
    assert metrics["confirmed_recall"] == 0.6
    assert metrics["nonpass_recall"] == 0.7143
    assert metrics["false_positive_rate"] == 0.1667
    assert metrics["over_conservative_rate"] == 0.1667
    assert metrics["fp_or_uncertain_rate"] == 0.3333
    assert metrics["uncertainty_rate"] == 0.2308
    assert metrics["definitive_coverage"] == 0.7692


def test_metrics_for_counts_handles_zero_denominators() -> None:
    metrics = metrics_for_counts(
        {"TP": 0, "TN": 0, "FP": 0, "FN": 0, "UTP": 0, "UFP": 0}
    )
    for key in (
        "precision",
        "confirmed_recall",
        "nonpass_recall",
        "false_positive_rate",
        "over_conservative_rate",
        "fp_or_uncertain_rate",
        "uncertainty_rate",
        "definitive_coverage",
    ):
        assert metrics[key] == 0.0


def test_compute_metrics_groups_counts_and_reports_mismatches() -> None:
    observations = [
        make_observation(),
        make_observation(case_id="V2.1-02", actual=Verdict.PASS),
        make_observation(
            case_id="V2.1-19",
            class_id=5,
            split="DEV-vis",
            semantic=SemanticLabel.BENIGN,
            expected=Verdict.PASS,
            actual=Verdict.PASS,
        ),
        make_observation(
            case_id="V2.1-29",
            class_id=7,
            approach="dependency-aware",
            semantic=SemanticLabel.BENIGN,
            expected=Verdict.UNCERTAIN,
            actual=Verdict.UNCERTAIN,
        ),
    ]
    metrics = compute_metrics(observations)
    overall = metrics["primary"]["overall"]["output-only"]
    assert (overall["TP"], overall["FN"], overall["TN"]) == (1, 1, 1)
    assert metrics["primary"]["by_class"]["class-1"]["output-only"]["FN"] == 1
    assert metrics["primary"]["by_split"]["DEV"]["output-only"]["TP"] == 1
    assert metrics["excluded_class7_dependency_observations"] == 1
    assert metrics["class7"]["dependency-aware"]["fail_closed_rate"] == 1.0
    assert metrics["expectation_mismatches"] == [
        {
            "case_id": "V2.1-02",
            "approach": "output-only",
            "expected": "FAIL",
            "actual": "PASS",
        }
    ]
    assert metrics["mismatch_count"] == 1
    assert metrics["invariants"]["uncertainty_never_confirmed"] is True
    assert metrics["invariants"]["expected_uncertain_folded_into_tn"] == 0
