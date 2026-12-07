from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from stepfork import Trace
from stepfork.cli.main import app
from stepfork.evaluation import EvaluationSpec
from stepfork.mutation.api import run_mutation_campaign
from stepfork.mutation.models import MutationError, MutationKind
from stepfork.mutation.operators import apply_mutation, generate_mutations
from stepfork.trace import RunEnd, RunStart, RunStatus, ToolCall, ToolResult

runner = CliRunner()


def complete_trace() -> Trace:
    trace = Trace(agent_name="mutation-demo")
    trace.add(RunStart(input={"question": "weather"}))
    trace.add(ToolCall(name="forecast", input={"city": "Kathmandu"}))
    trace.add(ToolResult(name="forecast", output={"sky": "sunny"}))
    trace.add(RunEnd(run_status=RunStatus.COMPLETED, output={"answer": "sunny"}))
    return trace


def spec() -> EvaluationSpec:
    return EvaluationSpec.model_validate(
        {
            "name": "forecast-contract",
            "output": {"equals": {"answer": "sunny"}},
            "trajectory": {
                "sequence": ["forecast"],
                "arguments": [{"name": "forecast", "value": {"city": "Kathmandu"}}],
            },
        }
    )


def test_generated_output_mutation_is_pure_and_detectable() -> None:
    trace = complete_trace()
    mutations = generate_mutations(trace, kinds=[MutationKind.CHANGED_OUTPUT])
    assert mutations
    changed = apply_mutation(trace, mutations[0])
    changed_end = changed.events[-1]
    original_end = trace.events[-1]
    assert isinstance(changed_end, RunEnd)
    assert isinstance(original_end, RunEnd)
    assert changed_end.output != original_end.output
    assert original_end.output == {"answer": "sunny"}


def test_campaign_reports_detected_mutations(tmp_path: Path) -> None:
    trace_path = complete_trace().save(tmp_path / "run.sftrace")

    report = run_mutation_campaign(
        trace_path,
        spec(),
        kinds=[MutationKind.CHANGED_OUTPUT],
    )

    assert report.baseline_passed
    assert report.total == report.killed + report.survived + report.invalid
    assert report.killed > 0


def test_campaign_rejects_a_baseline_that_fails_the_spec(tmp_path: Path) -> None:
    trace_path = complete_trace().save(tmp_path / "run.sftrace")
    invalid_spec = EvaluationSpec.model_validate(
        {"name": "wrong-answer", "output": {"equals": {"answer": "rainy"}}}
    )

    with pytest.raises(MutationError, match="baseline trace does not pass"):
        run_mutation_campaign(trace_path, invalid_spec)


def test_mutate_cli_emits_machine_readable_report(tmp_path: Path) -> None:
    trace_path = complete_trace().save(tmp_path / "run.sftrace")
    spec_path = tmp_path / "spec.json"
    spec_path.write_text(spec().model_dump_json(), encoding="utf-8")

    result = runner.invoke(
        app,
        [
            "mutate",
            str(trace_path),
            "--spec",
            str(spec_path),
            "--kind",
            "changed_output",
            "--json",
        ],
    )

    assert result.exit_code == 0, result.output
    payload = json.loads(result.stdout)
    assert payload["total"] > 0
    assert payload["killed"] == payload["total"]
