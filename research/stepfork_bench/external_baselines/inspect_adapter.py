"""Run Inspect AI's custom scorer directly on shared offline output cases."""

from __future__ import annotations

import argparse
import asyncio
import json
import statistics
import time
from pathlib import Path
from typing import Any

from inspect_ai.model import ModelOutput
from inspect_ai.scorer import CORRECT, INCORRECT, Score, Target, scorer
from inspect_ai.solver import TaskState

CASES = Path(__file__).with_name("cases.json")


@scorer(metrics=[])
def deterministic_json_subset():
    async def score(state: TaskState, target: Target) -> Score:
        actual = json.loads(state.output.completion)
        expected = json.loads(target.text or "{}")
        passed = isinstance(actual, dict) and all(
            actual.get(key) == value for key, value in expected.items()
        )
        return Score(
            value=CORRECT if passed else INCORRECT,
            answer=state.output.completion,
            explanation="required JSON fields match"
            if passed
            else "required field differs",
        )

    return score


def execute() -> dict[str, Any]:
    payload = json.loads(CASES.read_text(encoding="utf-8"))
    expected = json.dumps(payload["oracle"]["expected"], sort_keys=True)
    score = deterministic_json_subset()
    records = []
    for case in payload["cases"]:
        output = json.dumps(case["output"], sort_keys=True)
        state = TaskState(
            model="mockllm/fixture",
            sample_id=case["case_id"],
            epoch=1,
            input="Return the documented reimbursement cap and citation.",
            messages=[],
            output=ModelOutput.from_content("fixture", output),
        )
        target = Target(expected)
        started = time.perf_counter_ns()
        measured = asyncio.run(score(state, target))
        duration = time.perf_counter_ns() - started
        decision = measured.value == CORRECT
        records.append(
            {
                "case_id": case["case_id"],
                "decision": decision,
                "expected_decision": case["expected_decision"],
                "correct": decision == case["expected_decision"],
                "duration_ns": duration,
                "inspect_score": measured.value,
            }
        )
    return {
        "framework": "Inspect AI",
        "version": __import__("inspect_ai").__version__,
        "capability": "custom scorer API invoked directly; no model/task solver",
        "runtime_boundary": "per scorer call including asyncio.run overhead",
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
