from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


def test_executable_dataset_schema_provenance_and_review_state() -> None:
    root = Path(__file__).resolve().parents[2]
    dataset = root / "research/stepfork_bench/dataset"
    manifest = json.loads((dataset / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["task_count"] == 15
    provenance = json.loads((dataset / "provenance.json").read_text(encoding="utf-8"))
    assert provenance["dataset_id"] == manifest["dataset_id"]
    assert provenance["external_authors"] == []
    assert provenance["independent_reviewers"] == []
    manifest_ids = {entry["id"] for entry in manifest["tasks"]}
    assert set(provenance["tasks"]) == manifest_ids
    assert manifest["categories"] == {
        "tool_using": 3,
        "rag": 3,
        "customer_support": 3,
        "multi_step_workflow": 3,
        "mcp": 3,
    }
    ids = []
    mutation_ids: list[str] = []
    for entry in manifest["tasks"]:
        task = json.loads((dataset / entry["path"]).read_text(encoding="utf-8"))
        ids.append(task["task"]["id"])
        mutation_ids.extend(mutation["id"] for mutation in task["mutations"])
        task_doc = dataset / "tasks" / f"{task['task']['id']}.md"
        assert task_doc.is_file()
        assert task["schema_version"] == "1.0"
        assert task["task"]["specification"]
        assert task["task"]["specification_version"]
        assert task["baseline"]["steps"]
        assert task["claims"]["expected_output"] == task["baseline"]["output"]
        assert task["provenance"]["task_author"] == "project_maintainer"
        assert task["provenance"]["reviewer"] is None
        assert task["provenance"]["review_status"] == "pending_independent_review"
        assert len(task["mutations"]) >= 3
        assert {mutation["kind"] for mutation in task["mutations"]} == {
            "tool_argument_change",
            "tool_response_change",
            "missing_tool_call",
        }
        assert all(
            mutation["rationale"] and mutation["expected_outcome"]
            for mutation in task["mutations"]
        )
        assert task["benign_alternative"]["ground_truth"] == "spec_satisfying"
    assert len(ids) == len(set(ids)) == 15
    assert len(mutation_ids) == len(set(mutation_ids)) == 45


def test_dataset_runner_outputs_reproducible_task_and_aggregate_results(
    tmp_path: Path,
) -> None:
    root = Path(__file__).resolve().parents[2]
    runner = root / "research/stepfork_bench/run_dataset.py"
    paths = [tmp_path / "result-a.json", tmp_path / "result-b.json"]
    for output in paths:
        subprocess.run(
            [sys.executable, str(runner), "--output", str(output)],
            check=True,
            cwd=root,
            capture_output=True,
            text=True,
        )
    first, second = [json.loads(path.read_text(encoding="utf-8")) for path in paths]

    def without_timing(value: object) -> object:
        if isinstance(value, dict):
            return {
                key: without_timing(item)
                for key, item in value.items()
                if not key.endswith("_ns")
            }
        if isinstance(value, list):
            return [without_timing(item) for item in value]
        return value

    assert without_timing(first) == without_timing(second)
    assert first["task_count"] == 15
    assert len(first["task_fixture_sha256"]) == 15
    assert len(first["per_task"]) == 15
    assert len(first["per_task_mutations"]) == 180
    assert first["experiment_config_sha256"]
    assert first["frozen_replay"]["aggregate"]["mutation_detection_rate"] is None
    for strategy in (
        "output_assertions",
        "trajectory_assertions",
        "run_pinned_assertions",
        "claim_pinned_assertions",
    ):
        metrics = first["strategy_aggregates"][strategy]
        assert metrics["killed"] + metrics["survived"] + metrics["invalid"] == 45
        assert metrics["valid_mutations"] == metrics["killed"] + metrics["survived"]
        assert metrics["mutation_detection_rate"] == round(metrics["killed"] / 45, 6)
        assert first["benign_alternatives"]["aggregate"][strategy]["benign_cases"] == 15
    assert (
        first["benign_alternatives"]["aggregate"]["run_pinned_assertions"][
            "false_positive_rate"
        ]
        == 1
    )
