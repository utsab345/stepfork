from __future__ import annotations

import json
from pathlib import Path

from typer.testing import CliRunner

from stepfork.cli.main import app
from stepfork.evaluation import EvaluationSpec, evaluate_replay

REPO_ROOT = Path(__file__).resolve().parents[2]
BASELINE = REPO_ROOT / "examples" / "quickstart" / "baseline.sftrace"
EXPECTED_OUTPUT = {
    "order_id": "ORD-1001",
    "should_notify": True,
    "carrier": "FedEx",
}

runner = CliRunner()


def _spec() -> EvaluationSpec:
    return EvaluationSpec.model_validate(
        {
            "name": "quickstart-behavior",
            "output": {"equals": EXPECTED_OUTPUT},
            "trajectory": {
                "called": ["order_status"],
                "counts": {"order_status": 1},
                "max_steps": 1,
            },
        }
    )


def test_evaluate_replay_passes_for_fixed_agent() -> None:
    report = evaluate_replay(
        BASELINE,
        "examples.quickstart:run_agent_fixed",
        _spec(),
        import_root=REPO_ROOT,
    )

    assert report.passed is True
    assert report.observation.call_count == 1
    assert report.observation.tool_call_count == 1
    assert report.observation.output == EXPECTED_OUTPUT


def test_evaluate_replay_detects_buggy_agent() -> None:
    report = evaluate_replay(
        BASELINE,
        "examples.quickstart:run_agent",
        _spec(),
        import_root=REPO_ROOT,
    )

    assert report.passed is False
    assert report.score < 1.0
    assert any(
        check.name == "output.equals" and check.status.value == "failed"
        for check in report.checks
    )


def test_evaluate_cli_entrypoint(tmp_path: Path) -> None:
    spec_path = tmp_path / "spec.json"
    spec_path.write_text(_spec().model_dump_json())

    passed = runner.invoke(
        app,
        [
            "evaluate",
            str(BASELINE),
            "--spec",
            str(spec_path),
            "--entrypoint",
            "examples.quickstart:run_agent_fixed",
        ],
    )
    assert passed.exit_code == 0
    assert "Result: PASSED" in passed.stdout
    assert "replay" in passed.stdout

    failed = runner.invoke(
        app,
        [
            "evaluate",
            str(BASELINE),
            "--spec",
            str(spec_path),
            "--entrypoint",
            "examples.quickstart:run_agent",
            "--json",
        ],
    )
    assert failed.exit_code == 1
    payload = json.loads(failed.stdout)
    assert payload["passed"] is False
    assert payload["observation"]["tool_call_count"] == 1
