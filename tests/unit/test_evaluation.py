from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from stepfork import ToolCall, Trace
from stepfork.cli.main import app
from stepfork.evaluation import (
    CheckResult,
    CheckStatus,
    CustomCheck,
    EvaluationError,
    EvaluationSpec,
    Observation,
    evaluate_bundle,
    evaluate_observation,
    load_evaluation_spec,
    observation_from_trace,
)
from stepfork.evaluation.checks import summarize
from stepfork.trace import (
    ErrorEvent,
    EvidenceManifest,
    FailureInfo,
    RetrievalEvidenceRecord,
    RetrievalItem,
    RetrievalObservedItem,
    RetrievalQuery,
    RetrievalResults,
    RunEnd,
    RunStart,
    RunStatus,
    ToolResult,
    query_digest,
    retrieval_item_identity_digest,
    retrieval_results_digest,
)

runner = CliRunner()


def complete_trace() -> Trace:
    trace = Trace(agent_name="demo-agent")
    start = trace.add(RunStart(input={"question": "weather"}))
    call = trace.add(
        ToolCall(name="search", input={"query": "weather"}, parent_id=start.id)
    )
    result = trace.add(
        ToolResult(
            name="search",
            output={"items": [{"title": "forecast"}]},
            parent_id=call.id,
        )
    )
    trace.add(
        RunEnd(
            run_status=RunStatus.COMPLETED,
            output={"answer": "sunny", "confidence": 0.9},
            parent_id=result.id,
        )
    )
    return trace


def failed_trace() -> Trace:
    trace = Trace(
        agent_name="demo-agent",
        status=RunStatus.FAILED,
        failure=FailureInfo(type="ValueError", message="boom from tool", step=1),
    )
    start = trace.add(RunStart(input={}))
    trace.add(
        ErrorEvent(
            error_type="ValueError",
            message="boom from tool",
            step=1,
            parent_id=start.id,
        )
    )
    trace.add(
        RunEnd(run_status=RunStatus.FAILED, parent_id=start.id),
    )
    return trace


def retrieval_evidence(trace: Trace) -> EvidenceManifest:
    identity = {
        "chunk_id": "chunk-1",
        "document_id": "doc-1",
        "source_id": "kb",
        "version": "v1",
    }
    item_digest = retrieval_item_identity_digest(identity)
    record = RetrievalEvidenceRecord(
        evidence_id="evd_1",
        run_id=trace.run_id,
        event_id=trace.events[0].id,
        query=RetrievalQuery(query="weather", query_digest=query_digest("weather")),
        results=RetrievalResults(
            results_digest=retrieval_results_digest(
                [{"item_digest": item_digest, "rank": 1}]
            ),
            items=[RetrievalObservedItem(item_digest=item_digest, rank=1, score=0.9)],
        ),
        items=[RetrievalItem(item_digest=item_digest, document_id="doc-1")],
        top_k=5,
        result_count=1,
    )
    return EvidenceManifest(records=[record])


def passing_spec() -> EvaluationSpec:
    return EvaluationSpec.model_validate(
        {
            "name": "weather-answer",
            "output": {
                "equals": {"answer": "sunny", "confidence": 0.9},
                "subset": {"answer": "sunny"},
                "expected_type": "object",
                "required_paths": ["answer"],
                "forbidden_paths": ["error"],
            },
            "trajectory": {
                "called": ["search"],
                "not_called": ["delete"],
                "counts": {"search": 1},
                "arguments": [{"name": "search", "value": {"query": "weather"}}],
                "sequence": ["search"],
                "max_steps": 2,
            },
            "errors": {"should_fail": False},
        }
    )


def test_evaluate_recorded_trace_passes(tmp_path: Path) -> None:
    path = complete_trace().save(tmp_path / "run.sftrace", status=RunStatus.COMPLETED)

    report = evaluate_bundle(path, passing_spec())

    assert report.passed is True
    assert report.score == 1.0
    assert report.failed_count == 0
    assert report.error_count == 0
    assert report.observation.output == {"answer": "sunny", "confidence": 0.9}
    assert {check.name for check in report.checks} >= {
        "output.equals",
        "trajectory.called.search",
        "trajectory.sequence",
        "errors.should_fail",
    }


def test_output_failures_are_reported_individually(tmp_path: Path) -> None:
    path = complete_trace().save(tmp_path / "run.sftrace", status=RunStatus.COMPLETED)
    spec = EvaluationSpec.model_validate(
        {
            "name": "bad-output",
            "output": {
                "equals": {"answer": "rainy"},
                "expected_type": "array",
                "required_paths": ["missing"],
                "forbidden_paths": ["answer"],
                "text_contains": ["sunny"],
            },
        }
    )

    report = evaluate_bundle(path, spec)

    assert report.passed is False
    statuses = {check.name: check.status for check in report.checks}
    assert statuses["output.equals"] is CheckStatus.FAILED
    assert statuses["output.type"] is CheckStatus.FAILED
    assert statuses["output.required_paths"] is CheckStatus.FAILED
    assert statuses["output.forbidden_paths"] is CheckStatus.FAILED
    assert statuses["output.text"] is CheckStatus.FAILED


def test_trajectory_failures_are_reported_individually(tmp_path: Path) -> None:
    path = complete_trace().save(tmp_path / "run.sftrace", status=RunStatus.COMPLETED)
    spec = EvaluationSpec.model_validate(
        {
            "name": "bad-trajectory",
            "trajectory": {
                "called": ["missing"],
                "not_called": ["search"],
                "counts": {"search": 2},
                "arguments": [
                    {"name": "search", "value": {"query": "other"}},
                    {"name": "search", "value": {"query": "weather"}, "occurrence": 2},
                ],
                "order": [["search", "search"]],
                "sequence": ["search", "search"],
                "max_steps": 0,
            },
        }
    )

    report = evaluate_bundle(path, spec)

    assert report.passed is False
    statuses = {check.name: check.status for check in report.checks}
    assert statuses["trajectory.called.missing"] is CheckStatus.FAILED
    assert statuses["trajectory.not_called.search"] is CheckStatus.FAILED
    assert statuses["trajectory.count.search"] is CheckStatus.FAILED
    assert statuses["trajectory.arguments.search"] is CheckStatus.FAILED
    assert statuses["trajectory.arguments.search.2"] is CheckStatus.FAILED
    assert statuses["trajectory.order.search->search"] is CheckStatus.FAILED
    assert statuses["trajectory.sequence"] is CheckStatus.FAILED
    assert statuses["trajectory.max_steps"] is CheckStatus.FAILED


def test_error_expectations_use_manifest_failure(tmp_path: Path) -> None:
    path = failed_trace().save(
        tmp_path / "failed.sftrace",
        status=RunStatus.FAILED,
        failure=FailureInfo(type="ValueError", message="boom from tool", step=1),
    )
    spec = EvaluationSpec.model_validate(
        {
            "name": "expected-failure",
            "errors": {
                "should_fail": True,
                "error_type": "ValueError",
                "message_contains": ["boom"],
            },
        }
    )

    report = evaluate_bundle(path, spec)

    assert report.passed is True
    assert report.observation.status is RunStatus.FAILED
    assert report.observation.failure is not None
    assert report.observation.failure.type == "ValueError"

    wrong = spec.model_copy(
        update={
            "errors": spec.errors.model_copy(update={"error_type": "TimeoutError"})
            if spec.errors is not None
            else None
        }
    )
    failed = evaluate_bundle(path, wrong)
    assert failed.passed is False
    assert any(check.name == "errors.type" for check in failed.checks)


def test_retrieval_expectations() -> None:
    trace = complete_trace()
    manifest = retrieval_evidence(trace)
    observation = observation_from_trace(trace, evidence=manifest)
    record = manifest.records[0]
    assert isinstance(record, RetrievalEvidenceRecord)
    digest = record.results.items[0].item_digest if record.results else ""

    spec = EvaluationSpec.model_validate(
        {
            "name": "retrieval",
            "retrieval": {
                "required_evidence": True,
                "min_records": 1,
                "min_items": 1,
                "required_item_digests": [digest],
                "required_document_ids": ["doc-1"],
                "query_digest": query_digest("weather"),
                "results_digest": retrieval_results_digest(
                    [{"item_digest": digest, "rank": 1}]
                ),
            },
        }
    )

    report = evaluate_observation(observation, spec)
    assert report.passed is True

    missing = spec.model_copy(
        update={
            "retrieval": spec.retrieval.model_copy(
                update={
                    "required_document_ids": ["doc-missing"],
                    "required_item_digests": ["0" * 64],
                }
            )
            if spec.retrieval is not None
            else None
        }
    )
    failed = evaluate_observation(observation, missing)
    assert failed.passed is False
    assert any(
        check.name == "retrieval.required_documents"
        and check.status is CheckStatus.FAILED
        for check in failed.checks
    )


def test_retrieval_required_but_absent() -> None:
    observation = observation_from_trace(complete_trace())
    spec = EvaluationSpec.model_validate(
        {"name": "needs-evidence", "retrieval": {"required_evidence": True}}
    )

    report = evaluate_observation(observation, spec)

    assert report.passed is False
    assert any(
        check.name == "retrieval.present" and check.status is CheckStatus.FAILED
        for check in report.checks
    )


def test_custom_evaluators_and_missing_registration() -> None:
    observation = observation_from_trace(complete_trace())

    def has_answer(obs: Observation) -> CheckResult:
        return CheckResult(
            name="custom.has_answer",
            kind="custom",
            status=CheckStatus.PASSED
            if isinstance(obs.output, dict) and "answer" in obs.output
            else CheckStatus.FAILED,
        )

    custom: dict[str, CustomCheck] = {"has_answer": has_answer}
    spec = EvaluationSpec.model_validate(
        {"name": "custom", "custom": [{"name": "has_answer"}]}
    )
    report = evaluate_observation(observation, spec, custom=custom)
    assert report.passed is True
    assert any(check.name == "custom.has_answer" for check in report.checks)

    missing = evaluate_observation(observation, spec)
    assert missing.passed is False
    assert any(check.status is CheckStatus.ERROR for check in missing.checks)


def test_custom_evaluator_exception_becomes_error() -> None:
    observation = observation_from_trace(complete_trace())

    def broken(obs: Observation) -> bool:
        raise RuntimeError("nope")

    spec = EvaluationSpec.model_validate(
        {"name": "custom-error", "custom": [{"name": "broken"}]}
    )
    report = evaluate_observation(observation, spec, custom={"broken": broken})
    assert report.passed is False
    assert any(
        check.status is CheckStatus.ERROR and "RuntimeError" in check.message
        for check in report.checks
    )


def test_divergence_is_an_error_check() -> None:
    observation = observation_from_trace(complete_trace())
    diverged = Observation(
        trace=observation.trace,
        output=observation.output,
        status=observation.status,
        failure=observation.failure,
        calls=observation.calls,
        divergence="mismatch at step 2",
    )
    spec = EvaluationSpec.model_validate(
        {"name": "x", "errors": {"should_fail": False}}
    )
    report = evaluate_observation(diverged, spec)
    assert report.passed is False
    assert any(
        check.name == "replay.complete" and check.status is CheckStatus.ERROR
        for check in report.checks
    )


def test_report_redacts_sensitive_output() -> None:
    trace = complete_trace()
    trace.events[-1] = trace.events[-1].model_copy(
        update={"output": {"api_key": "sk-abcdefgh12345678"}}
    )
    observation = observation_from_trace(trace)

    spec = EvaluationSpec.model_validate(
        {"name": "secret", "output": {"equals": {"api_key": "[REDACTED]"}}}
    )
    report = evaluate_observation(observation, spec)

    assert report.observation.output == {"api_key": "[REDACTED]"}
    assert "sk-abcdefgh12345678" not in report.model_dump_json()


def test_observation_summary_counts() -> None:
    trace = complete_trace()
    observation = observation_from_trace(trace)
    summary = summarize(observation)
    assert summary.call_count == 1
    assert summary.tool_call_count == 1
    assert summary.llm_call_count == 0


def test_load_spec_errors(tmp_path: Path) -> None:
    invalid_json = tmp_path / "bad.json"
    invalid_json.write_text("{")
    with pytest.raises(EvaluationError, match="not valid JSON"):
        load_evaluation_spec(invalid_json)

    unknown_key = tmp_path / "unknown.json"
    unknown_key.write_text(json.dumps({"name": "x", "unknown": True}))
    with pytest.raises(EvaluationError, match="invalid evaluation spec"):
        load_evaluation_spec(unknown_key)

    empty = tmp_path / "empty.json"
    empty.write_text(json.dumps({"name": "x"}))
    with pytest.raises(EvaluationError, match="at least one expectation"):
        load_evaluation_spec(empty)

    with pytest.raises(EvaluationError, match="unable to read"):
        load_evaluation_spec(tmp_path / "missing.json")


def test_evaluate_cli_pass_fail_and_json(tmp_path: Path) -> None:
    path = complete_trace().save(tmp_path / "run.sftrace", status=RunStatus.COMPLETED)
    spec_path = tmp_path / "spec.json"
    spec_path.write_text(passing_spec().model_dump_json())
    failing_path = tmp_path / "failing.json"
    failing_path.write_text(
        EvaluationSpec.model_validate(
            {"name": "failing", "output": {"equals": {"answer": "rainy"}}}
        ).model_dump_json()
    )

    passed = runner.invoke(app, ["evaluate", str(path), "--spec", str(spec_path)])
    assert passed.exit_code == 0
    assert "Result: PASSED" in passed.stdout

    failed = runner.invoke(app, ["evaluate", str(path), "--spec", str(failing_path)])
    assert failed.exit_code == 1
    assert "Result: FAILED" in failed.stdout

    as_json = runner.invoke(
        app,
        ["evaluate", str(path), "--spec", str(failing_path), "--json"],
    )
    assert as_json.exit_code == 1
    payload = json.loads(as_json.stdout)
    assert payload["passed"] is False
    assert payload["checks"]


def test_evaluate_cli_invalid_input_exits_two(tmp_path: Path) -> None:
    path = complete_trace().save(tmp_path / "run.sftrace", status=RunStatus.COMPLETED)
    bad_spec = tmp_path / "bad.json"
    bad_spec.write_text("{}")

    bad = runner.invoke(app, ["evaluate", str(path), "--spec", str(bad_spec)])
    assert bad.exit_code == 2

    missing = runner.invoke(
        app,
        ["evaluate", str(tmp_path / "missing.sftrace"), "--spec", str(bad_spec)],
    )
    assert missing.exit_code == 2

    good_spec = tmp_path / "good.json"
    good_spec.write_text(passing_spec().model_dump_json())
    missing_trace = runner.invoke(
        app,
        ["evaluate", str(tmp_path / "missing.sftrace"), "--spec", str(good_spec)],
    )
    assert missing_trace.exit_code == 2

    bad_threshold = runner.invoke(
        app,
        [
            "evaluate",
            str(path),
            "--spec",
            str(good_spec),
            "--fail-under",
            "2",
        ],
    )
    assert bad_threshold.exit_code == 2


def test_evaluate_cli_writes_report(tmp_path: Path) -> None:
    path = complete_trace().save(tmp_path / "run.sftrace", status=RunStatus.COMPLETED)
    spec_path = tmp_path / "spec.json"
    spec_path.write_text(passing_spec().model_dump_json())
    report_path = tmp_path / "report.json"

    result = runner.invoke(
        app,
        [
            "evaluate",
            str(path),
            "--spec",
            str(spec_path),
            "--output",
            str(report_path),
        ],
    )
    assert result.exit_code == 0
    payload = json.loads(report_path.read_text())
    assert payload["passed"] is True
    assert "observation" in payload
