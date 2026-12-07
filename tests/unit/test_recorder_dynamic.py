from __future__ import annotations

from pathlib import Path

import pytest

from stepfork import ReplaySession, record, trace_tool_call
from stepfork.replay import RecordedDependencyError
from stepfork.trace import EventStatus, ToolCall, ToolResult, Trace

EXECUTIONS: list[str] = []


def test_dynamic_tool_records_and_replays(tmp_path: Path) -> None:
    path = tmp_path / "dynamic.sftrace"
    EXECUTIONS.clear()

    with record("dynamic-agent", output=path) as session:
        with trace_tool_call(name="search", arguments={"query": "x"}) as call:
            EXECUTIONS.append("search")
            call.set_result({"hits": [1]})
        session.set_output({"ok": True})

    trace = Trace.load(path)
    calls = [event for event in trace.events if isinstance(event, ToolCall)]
    results = [event for event in trace.events if isinstance(event, ToolResult)]
    assert calls[0].name == "search"
    assert results[0].output == {"hits": [1]}
    assert EXECUTIONS == ["search"]

    EXECUTIONS.clear()
    with ReplaySession.from_trace(path) as replay:
        with trace_tool_call(name="search", arguments={"query": "x"}) as call:
            assert call.substituted is True
            assert call.substitute() == {"hits": [1]}
        replay.verify_complete()
    assert EXECUTIONS == []


def test_dynamic_tool_records_failure_and_replays_it(tmp_path: Path) -> None:
    path = tmp_path / "dynamic-failure.sftrace"

    with (
        pytest.raises(ValueError),
        record("dynamic-agent", output=path),
        trace_tool_call(name="charge", arguments={"amount": 5}),
    ):
        raise ValueError("declined")

    trace = Trace.load(path)
    results = [event for event in trace.events if isinstance(event, ToolResult)]
    assert results[0].status is EventStatus.ERROR
    assert results[0].output == {
        "error_type": "ValueError",
        "message": "declined",
    }

    with (
        ReplaySession.from_trace(path),
        pytest.raises(RecordedDependencyError),
        trace_tool_call(name="charge", arguments={"amount": 5}),
    ):
        raise AssertionError("body must not run during substitution")


def test_dynamic_tool_passthrough_has_no_side_effects(tmp_path: Path) -> None:
    with trace_tool_call(name="free", arguments={}) as call:
        assert call.passthrough is True
        assert call.substituted is False
        call.set_result({"value": 1})
    assert not (tmp_path / "unused.sftrace").exists()


def test_dynamic_tool_rejects_empty_name() -> None:
    with (
        pytest.raises(ValueError, match="non-empty"),
        trace_tool_call(name="", arguments={}),
    ):
        pass
