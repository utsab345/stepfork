"""Run DeepEval's custom metric on the shared offline JSON output cases."""

from __future__ import annotations

import argparse
import json
import statistics
import time
from pathlib import Path
from typing import Any

from deepeval.metrics import BaseMetric
from deepeval.test_case import LLMTestCase

CASES = Path(__file__).with_name("cases.json")


class JsonSubsetMetric(BaseMetric):
    """Deterministic field equality metric; it never invokes an LLM."""

    threshold = 1.0
    async_mode = False
    include_reason = True

    @property
    def __name__(self) -> str:
        return "Stepfork deterministic JSON subset"

    def measure(self, test_case: LLMTestCase, *args: Any, **kwargs: Any) -> float:
        actual = json.loads(test_case.actual_output)
        expected = json.loads(test_case.expected_output or "{}")
        passed = isinstance(actual, dict) and all(
            actual.get(key) == value for key, value in expected.items()
        )
        self.score = 1.0 if passed else 0.0
        self.success = passed
        self.reason = "required fields match" if passed else "required field differs"
        return self.score

    async def a_measure(
        self, test_case: LLMTestCase, *args: Any, **kwargs: Any
    ) -> float:
        return self.measure(test_case)


def execute() -> dict[str, Any]:
    payload = json.loads(CASES.read_text(encoding="utf-8"))
    cases = payload["cases"]
    expected_output = json.dumps(payload["oracle"]["expected"], sort_keys=True)
    records = []
    for case in cases:
        metric = JsonSubsetMetric()
        test_case = LLMTestCase(
            input="Return the documented reimbursement cap and citation.",
            actual_output=json.dumps(case["output"], sort_keys=True),
            expected_output=expected_output,
        )
        started = time.perf_counter_ns()
        decision = metric.measure(test_case)
        duration = time.perf_counter_ns() - started
        records.append(
            {
                "case_id": case["case_id"],
                "decision": bool(decision),
                "expected_decision": case["expected_decision"],
                "correct": bool(decision) == case["expected_decision"],
                "duration_ns": duration,
                "metric_reason": metric.reason,
            }
        )
    return {
        "framework": "DeepEval",
        "version": __import__("deepeval").__version__,
        "capability": (
            "BaseMetric custom deterministic metric; no model or cloud logging"
        ),
        "runtime_boundary": "per metric.measure call, excluding interpreter startup",
        "cases": records,
        "aggregate": {
            "cases": len(records),
            "passed": sum(item["decision"] for item in records),
            "false_accepts": sum(
                item["decision"] and not item["expected_decision"] for item in records
            ),
            "false_rejections": sum(
                not item["decision"] and item["expected_decision"] for item in records
            ),
            "median_runtime_ns": int(
                statistics.median(item["duration_ns"] for item in records)
            ),
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = execute()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
