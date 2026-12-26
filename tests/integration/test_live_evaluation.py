from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import pytest

from stepfork import (
    ReplaySession,
    allm_request,
    llm_request,
    record,
    trace_tool,
    trace_tool_call,
)
from stepfork.evaluation import (
    EvaluationSpec,
    evaluate_observation,
    evaluate_replay,
    observation_from_replay,
)
from stepfork.fork import ForkPoint, OverrideSpec, fork_trace
from stepfork.trace import RunStatus, Trace
from stepfork.trace.hashing import hash_json

IMPORT_ROOT = Path(__file__).parent
_TOOL_VALUE: Any = {"value": "recorded"}
_TOOL_ERROR: str | None = None
_TOOL_CALLS = 0
_DYNAMIC_VALUE: Any = {"value": "dynamic-recorded"}


@trace_tool(name="live_lookup")
def _live_lookup() -> Any:
    global _TOOL_CALLS
    _TOOL_CALLS += 1
    if _TOOL_ERROR is not None:
        raise RuntimeError(_TOOL_ERROR)
    return _TOOL_VALUE


def _tool_agent() -> Any:
    return _live_lookup()


def _dynamic_agent() -> Any:
    with trace_tool_call(
        name="dynamic_lookup",
        arguments={"query": "current"},
    ) as call:
        if call.substituted:
            result = call.substitute()
        else:
            result = _DYNAMIC_VALUE
            call.set_result(result)
    return result


def _llm_agent() -> Any:
    return llm_request(
        provider="test",
        model="deterministic",
        input={"prompt": "answer"},
        call=lambda: {"answer": "live"},
    )


async def _async_llm_agent() -> Any:
    async def call() -> dict[str, str]:
        return {"answer": "async-live"}

    return await allm_request(
        provider="test",
        model="async-deterministic",
        input={"prompt": "answer"},
        call=call,
    )


def _tool_spec(
    *,
    output: Any,
    final: Any | None = None,
    should_fail: bool | None = None,
) -> EvaluationSpec:
    expectation: dict[str, Any] = {
        "name": "live-tool-outcome",
        "trajectory": {"outputs": [{"name": "live_lookup", "value": output}]},
    }
    if final is not None:
        expectation["output"] = {"equals": final}
    if should_fail is not None:
        expectation["errors"] = {"should_fail": should_fail}
    return EvaluationSpec.model_validate(expectation)


def _record_tool(path: Path, *, error: str | None = None, value: Any = None) -> None:
    global _TOOL_ERROR, _TOOL_VALUE
    _TOOL_ERROR = error
    _TOOL_VALUE = value
    if error is None:
        with record("live-evaluation-test", output=path):
            _live_lookup()
    else:
        with (
            pytest.raises(RuntimeError, match=error),
            record("live-evaluation-test", output=path),
        ):
            _live_lookup()


def test_historical_tool_failure_live_success_uses_current_outcome(
    tmp_path: Path,
) -> None:
    global _TOOL_ERROR, _TOOL_VALUE
    path = tmp_path / "historically-failed.sftrace"
    _record_tool(path, error="historical outage")
    source = Trace.load(path)
    assert source.status is RunStatus.FAILED

    _TOOL_ERROR = None
    _TOOL_VALUE = {"value": "recovered"}
    report = evaluate_replay(
        path,
        "test_live_evaluation:_tool_agent",
        _tool_spec(
            output={"value": "recovered"},
            final={"value": "recovered"},
            should_fail=False,
        ),
        mode="live",
        allow_live_tools={"live_lookup"},
        import_root=IMPORT_ROOT,
    )

    assert report.passed is True
    assert report.observation.status is RunStatus.COMPLETED
    assert report.observation.replay_mode == "live"
    assert report.observation.source_status is RunStatus.FAILED
    assert report.observation.source_failure is not None
    assert report.observation.source_failure.message == "historical outage"
    assert report.observation.failure is None
    assert report.observation.output == {"value": "recovered"}
    assert any(
        check.name == "trajectory.output.live_lookup" and check.status.value == "passed"
        for check in report.checks
    )


def _check(report: Any, name: str) -> Any:
    return next(check for check in report.checks if check.name == name)


def test_historical_success_live_tool_failure_cannot_pass_stale_output_check(
    tmp_path: Path,
) -> None:
    global _TOOL_ERROR, _TOOL_VALUE
    path = tmp_path / "historically-successful.sftrace"
    _record_tool(path, value={"value": "historical"})
    _TOOL_ERROR = "current outage"

    report = evaluate_replay(
        path,
        "test_live_evaluation:_tool_agent",
        _tool_spec(output={"value": "historical"}),
        mode="live",
        allow_live_tools={"live_lookup"},
        import_root=IMPORT_ROOT,
    )

    assert report.passed is False
    assert report.observation.execution_error == "current outage"
    assert report.observation.failure is not None
    assert report.observation.failure.type == "RuntimeError"
    assert report.observation.source_status is RunStatus.COMPLETED
    assert _check(report, "trajectory.output.live_lookup").status.value == "failed"
    execution_check = _check(report, "replay.execution")
    assert execution_check.status.value == "failed"
    assert execution_check.details["failed_calls"] == [
        {"name": "live_lookup", "error_type": "RuntimeError"}
    ]


def test_changed_live_output_and_frozen_replay_keep_distinct_values(
    tmp_path: Path,
) -> None:
    global _TOOL_ERROR, _TOOL_VALUE, _TOOL_CALLS
    path = tmp_path / "changed-output.sftrace"
    _record_tool(path, value={"value": "historical"})
    _TOOL_ERROR = None
    _TOOL_VALUE = {"value": "current"}
    before_frozen = _TOOL_CALLS

    live = evaluate_replay(
        path,
        "test_live_evaluation:_tool_agent",
        _tool_spec(output={"value": "current"}),
        mode="live",
        allow_live_tools={"live_lookup"},
        import_root=IMPORT_ROOT,
    )
    frozen = evaluate_replay(
        path,
        "test_live_evaluation:_tool_agent",
        _tool_spec(output={"value": "historical"}),
        mode="frozen",
        import_root=IMPORT_ROOT,
    )

    assert live.passed is True
    assert _check(live, "trajectory.output.live_lookup").details["actual"] == [
        {"value": "current"}
    ]
    assert frozen.passed is True
    assert _check(frozen, "trajectory.output.live_lookup").details["actual"] == [
        {"value": "historical"}
    ]
    assert before_frozen + 1 == _TOOL_CALLS


def test_live_final_and_per_call_assertions_use_same_execution(
    tmp_path: Path,
) -> None:
    global _TOOL_ERROR, _TOOL_VALUE
    path = tmp_path / "consistent-output.sftrace"
    _record_tool(path, value={"value": "historical"})
    _TOOL_ERROR = None
    _TOOL_VALUE = {"value": "current"}

    report = evaluate_replay(
        path,
        "test_live_evaluation:_tool_agent",
        _tool_spec(
            output={"value": "current"},
            final={"value": "current"},
        ),
        mode="live",
        allow_live_tools={"live_lookup"},
        import_root=IMPORT_ROOT,
    )

    assert report.passed is True
    assert report.observation.output == {"value": "current"}
    assert report.observation.source_status is RunStatus.COMPLETED
    assert report.observation.source_failure is None
    assert {
        name: _check(report, name).status.value
        for name in ("output.equals", "trajectory.output.live_lookup")
    } == {
        "output.equals": "passed",
        "trajectory.output.live_lookup": "passed",
    }


@pytest.mark.parametrize("replacement", [{"approved": False}, None])
def test_frozen_replay_evaluates_the_forked_output_digest(
    tmp_path: Path, replacement: dict[str, bool] | None
) -> None:
    source = tmp_path / "source.sftrace"
    forked = tmp_path / "forked.sftrace"
    _record_tool(source, value={"approved": True})
    result = fork_trace(
        source,
        ForkPoint(event_id=None, step=2),
        overrides=[OverrideSpec(step=2, output=replacement)],
        output_path=forked,
    )
    assert result.success, result.error_message

    with ReplaySession.from_trace(forked) as replay:
        output = _tool_agent()
        replay.verify_complete()
        observation = observation_from_replay(replay, output=output)

    assert output == replacement
    assert observation.calls[0].output_digest == hash_json(output)
    assert replay.matched[0].recorded_output_digest == hash_json({"approved": True})


@pytest.mark.parametrize("error", [None, "current outage"])
def test_live_null_and_failure_do_not_reuse_the_recorded_digest(
    tmp_path: Path, error: str | None
) -> None:
    global _TOOL_ERROR, _TOOL_VALUE
    path = tmp_path / "changed.sftrace"
    _record_tool(path, value={"value": "historical"})
    _TOOL_VALUE = None
    _TOOL_ERROR = error
    with ReplaySession.from_trace(
        path, mode="live", allow_live_tools={"live_lookup"}
    ) as replay:
        if error is None:
            assert _tool_agent() is None
        else:
            with pytest.raises(RuntimeError, match=error):
                _tool_agent()
        replay.verify_complete()
        call = observation_from_replay(replay).calls[0]

    assert call.output_digest == (hash_json(None) if error is None else None)


def test_dynamic_tool_live_result_reaches_evaluation(tmp_path: Path) -> None:
    global _DYNAMIC_VALUE
    path = tmp_path / "dynamic.sftrace"
    _DYNAMIC_VALUE = {"value": "dynamic-recorded"}
    with record("dynamic-evaluation-test", output=path):
        _dynamic_agent()
    _DYNAMIC_VALUE = {"value": "dynamic-live"}
    spec = EvaluationSpec.model_validate(
        {
            "name": "dynamic-live-result",
            "trajectory": {
                "outputs": [{"name": "dynamic_lookup", "value": _DYNAMIC_VALUE}]
            },
        }
    )

    report = evaluate_replay(
        path,
        "test_live_evaluation:_dynamic_agent",
        spec,
        mode="live",
        allow_live_tools={"dynamic_lookup"},
        import_root=IMPORT_ROOT,
    )

    assert report.passed is True
    assert _check(report, "trajectory.output.dynamic_lookup").details["actual"] == [
        {"value": "dynamic-live"}
    ]


def test_executed_call_without_reported_outcome_is_not_treated_as_success(
    tmp_path: Path,
) -> None:
    path = tmp_path / "missing-outcome.sftrace"
    _record_tool(path, value={"value": "historical"})
    with ReplaySession.from_trace(
        path, mode="live", allow_live_tools={"live_lookup"}
    ) as replay:
        replay.before_tool(name="live_lookup", input={})
        replay.verify_complete()
        observation = observation_from_replay(
            replay,
            output={"value": "historical"},
        )
    report = evaluate_observation(
        observation,
        _tool_spec(output={"value": "historical"}),
    )

    assert observation.calls[0].status.value == "error"
    assert observation.calls[0].error_type == "MissingExecutionOutcome"
    assert observation.calls[0].output_digest is None
    assert report.passed is False
    assert _check(report, "replay.execution").status.value == "failed"


@pytest.mark.parametrize(
    ("agent", "model", "expected"),
    [
        (_llm_agent, "deterministic", {"answer": "live"}),
        (None, "async-deterministic", {"answer": "async-live"}),
    ],
)
def test_live_llm_result_is_captured(
    tmp_path: Path,
    agent: Any,
    model: str,
    expected: Any,
) -> None:
    path = tmp_path / f"{model}.sftrace"
    with record("llm-evaluation-test", output=path):
        if agent is None:
            asyncio.run(_async_llm_agent())
        else:
            agent()
    entrypoint = (
        "test_live_evaluation:_async_llm_agent"
        if agent is None
        else "test_live_evaluation:_llm_agent"
    )

    report = evaluate_replay(
        path,
        entrypoint,
        EvaluationSpec.model_validate(
            {"name": "llm-live-result", "output": {"equals": expected}}
        ),
        mode="live",
        import_root=IMPORT_ROOT,
    )

    assert report.passed is True
    with ReplaySession.from_trace(path, mode="live") as replay:
        if agent is None:
            asyncio.run(_async_llm_agent())
        else:
            agent()
        replay.verify_complete()
    assert replay.executed_calls[0].kind == "llm"
    assert replay.executed_calls[0].output == expected
