from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


def test_offline_benchmark_emits_stratified_results(tmp_path: Path) -> None:
    root = Path(__file__).resolve().parents[2]
    output = tmp_path / "result.json"
    repeated_output = tmp_path / "repeated-result.json"
    command = [
        sys.executable,
        str(root / "research/stepfork_bench/run.py"),
        "--output",
    ]
    subprocess.run(
        [*command, str(output)],
        check=True,
        cwd=root,
        capture_output=True,
        text=True,
    )
    subprocess.run(
        [*command, str(repeated_output)],
        check=True,
        cwd=root,
        capture_output=True,
        text=True,
    )

    result = json.loads(output.read_text(encoding="utf-8"))
    repeated = json.loads(repeated_output.read_text(encoding="utf-8"))

    def without_timings(value: object) -> object:
        if isinstance(value, dict):
            return {
                key: without_timings(item)
                for key, item in value.items()
                if not key.endswith("_ns")
            }
        if isinstance(value, list):
            return [without_timings(item) for item in value]
        return value

    assert without_timings(result) == without_timings(repeated)
    assert result["classification"].startswith("controlled synthetic pilot")
    assert result["mutant_count"] == 6
    assert result["experiment_config"]["schema_version"] == "0.1"
    assert len(result["experiment_config_sha256"]) == 64
    assert len(result["per_task"]) == 1
    assert len(result["baseline_evaluation_runtime"]) == 4
    assert len(result["by_mutation_kind"]) == 6
    assert {case["mutation_kind"] for case in result["cases"]} == {
        "tool_arguments",
        "missing_tool_call",
        "altered_tool_response",
        "reordered_calls",
        "changed_output",
        "missing_retrieval_evidence",
    }
    for strategy in (
        "output_assertions",
        "trajectory_assertions",
        "run_pinned_assertions",
        "claim_pinned_assertions",
    ):
        metrics = result["strategies"][strategy]
        assert metrics["killed"] + metrics["survived"] + metrics["invalid"] == 6
        assert metrics["mutation_detection_rate"] == round(metrics["killed"] / 6, 6)
        assert (
            sum(
                case["false_negative"]
                for case in result["cases"]
                if case["strategy"] == strategy
            )
            == metrics["survived"]
        )
    assert result["strategies"]["frozen_replay"]["mutation_detection_rate"] is None
    benign = result["benign_alternative"]["outcomes"]
    assert benign["run_pinned_assertions"]["false_positive"] is True
    assert benign["claim_pinned_assertions"]["false_positive"] is False
    for outcome in benign.values():
        assert outcome["false_positive_rate"] == int(outcome["false_positive"])
