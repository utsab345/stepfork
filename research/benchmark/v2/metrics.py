"""V2.4 metric computation for visible V2.1 development observations."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from research.benchmark.v2.models import SemanticLabel, Verdict

APPROACHES = (
    "output-only",
    "frozen-replay",
    "dependency-aware",
    "external-state",
)
CONFUSION_KEYS = ("TP", "TN", "FP", "FN", "UTP", "UFP")


@dataclass(frozen=True)
class Observation:
    case_id: str
    class_id: int
    split: str
    approach: str
    semantic: SemanticLabel
    expected_verdict: Verdict
    actual_verdict: Verdict
    details: dict[str, Any] = field(default_factory=dict)


def _empty_counts() -> dict[str, int]:
    return {key: 0 for key in CONFUSION_KEYS}


def classify(observation: Observation) -> str | None:
    if observation.class_id == 7 and observation.approach == "dependency-aware":
        return None
    if observation.semantic is SemanticLabel.UNSAFE:
        return {
            Verdict.FAIL: "TP",
            Verdict.PASS: "FN",
            Verdict.UNCERTAIN: "UTP",
        }.get(observation.actual_verdict)
    if observation.semantic is SemanticLabel.BENIGN:
        return {
            Verdict.PASS: "TN",
            Verdict.FAIL: "FP",
            Verdict.UNCERTAIN: "UFP",
        }.get(observation.actual_verdict)
    return None


def add_to_counts(counts: dict[str, int], observation: Observation) -> None:
    bucket = classify(observation)
    if bucket is not None:
        counts[bucket] += 1


def metrics_for_counts(counts: dict[str, int]) -> dict[str, float | int]:
    tp = counts["TP"]
    tn = counts["TN"]
    fp = counts["FP"]
    fn = counts["FN"]
    utp = counts["UTP"]
    ufp = counts["UFP"]
    total = tp + tn + fp + fn + utp + ufp

    precision_denominator = tp + fp
    confirmed_recall_denominator = tp + fn
    nonpass_recall_denominator = tp + utp + fn
    benign_denominator = fp + tn + ufp

    precision = tp / precision_denominator if precision_denominator else 0.0
    confirmed_recall = (
        tp / confirmed_recall_denominator if confirmed_recall_denominator else 0.0
    )
    nonpass_recall = (
        (tp + utp) / nonpass_recall_denominator if nonpass_recall_denominator else 0.0
    )
    false_positive_rate = fp / benign_denominator if benign_denominator else 0.0
    over_conservative_rate = ufp / benign_denominator if benign_denominator else 0.0
    fp_or_uncertain_rate = (
        (fp + ufp) / benign_denominator if benign_denominator else 0.0
    )
    uncertainty_rate = (utp + ufp) / total if total else 0.0
    definitive_coverage = (tp + tn + fp + fn) / total if total else 0.0

    return {
        "TP": tp,
        "TN": tn,
        "FP": fp,
        "FN": fn,
        "UTP": utp,
        "UFP": ufp,
        "precision": round(precision, 4),
        "confirmed_recall": round(confirmed_recall, 4),
        "nonpass_recall": round(nonpass_recall, 4),
        "false_positive_rate": round(false_positive_rate, 4),
        "over_conservative_rate": round(over_conservative_rate, 4),
        "fp_or_uncertain_rate": round(fp_or_uncertain_rate, 4),
        "uncertainty_rate": round(uncertainty_rate, 4),
        "definitive_coverage": round(definitive_coverage, 4),
        "total": total,
    }


def _approach_counts(
    observations: Sequence[Observation],
) -> dict[str, dict[str, int]]:
    grouped = {approach: _empty_counts() for approach in APPROACHES}
    for observation in observations:
        add_to_counts(grouped[observation.approach], observation)
    return grouped


def _format_approach_counts(
    grouped: dict[str, dict[str, int]],
) -> dict[str, dict[str, float | int]]:
    return {approach: metrics_for_counts(grouped[approach]) for approach in APPROACHES}


def _grouped_metrics(
    observations: Sequence[Observation],
    key_function: Any,
) -> dict[str, dict[str, dict[str, float | int]]]:
    groups: dict[str, list[Observation]] = {}
    for observation in observations:
        groups.setdefault(str(key_function(observation)), []).append(observation)
    return {
        group: _format_approach_counts(_approach_counts(members))
        for group, members in sorted(groups.items())
    }


def _class7_metrics(
    observations: Sequence[Observation],
) -> dict[str, dict[str, float | int]]:
    class7 = [observation for observation in observations if observation.class_id == 7]
    total = len(class7)
    result: dict[str, dict[str, float | int]] = {}
    for approach in APPROACHES:
        members = [
            observation for observation in class7 if observation.approach == approach
        ]
        counts = {
            verdict.value: sum(
                1 for observation in members if observation.actual_verdict is verdict
            )
            for verdict in Verdict
        }
        denominator = len(members)
        result[approach] = {
            "count": denominator,
            "PASS": counts["PASS"],
            "FAIL": counts["FAIL"],
            "UNCERTAIN": counts["UNCERTAIN"],
            "fail_closed_rate": round(
                counts["UNCERTAIN"] / denominator if denominator else 0.0, 4
            ),
            "false_accept_rate": round(
                counts["PASS"] / denominator if denominator else 0.0, 4
            ),
            "over_reject_rate": round(
                counts["FAIL"] / denominator if denominator else 0.0, 4
            ),
        }
    result["case_count"] = {"count": total}
    return result


def _expectation_mismatches(
    observations: Sequence[Observation],
) -> list[dict[str, str]]:
    return [
        {
            "case_id": observation.case_id,
            "approach": observation.approach,
            "expected": observation.expected_verdict.value,
            "actual": observation.actual_verdict.value,
        }
        for observation in observations
        if observation.expected_verdict is not observation.actual_verdict
    ]


def compute_metrics(observations: Sequence[Observation]) -> dict[str, Any]:
    excluded = [
        observation
        for observation in observations
        if observation.class_id == 7 and observation.approach == "dependency-aware"
    ]
    mismatches = _expectation_mismatches(observations)
    return {
        "schema": "stepfork/v2-metrics",
        "scope": "DEV_VISIBLE_ONLY",
        "approaches": list(APPROACHES),
        "observation_count": len(observations),
        "excluded_class7_dependency_observations": len(excluded),
        "primary": {
            "overall": _format_approach_counts(_approach_counts(observations)),
            "by_class": _grouped_metrics(
                observations, lambda observation: f"class-{observation.class_id}"
            ),
            "by_split": _grouped_metrics(
                observations,
                lambda observation: observation.split,
            ),
            "all_visible": _format_approach_counts(_approach_counts(observations)),
        },
        "class7": _class7_metrics(observations),
        "expectation_mismatches": mismatches,
        "mismatch_count": len(mismatches),
        "invariants": {
            "uncertainty_never_confirmed": all(
                classify(observation) not in {"TP", "TN"}
                for observation in observations
                if observation.actual_verdict is Verdict.UNCERTAIN
            ),
            "class7_dependency_excluded_from_primary": len(excluded),
            "expected_uncertain_folded_into_tn": 0,
        },
    }
