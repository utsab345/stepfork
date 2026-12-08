"""Dynamic tool boundaries whose names are only known at runtime.

Static ``@trace_tool`` decorators cannot instrument tools discovered from a
remote server. :func:`trace_tool_call` provides the same record/replay
semantics for a name and argument payload supplied at the call site. It is the
primitive used by the MCP integration.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from stepfork.recorder.session import RecordingSession, active_recorder
from stepfork.replay.session import ReplayDecision, active_replay
from stepfork.trace import JsonValue, ReplayPolicy, ToolCall
from stepfork.trace.jsonable import Serializer, to_json_value


class DynamicToolCall:
    """Handle for one dynamic tool invocation.

    When ``substituted`` is true, return :meth:`substitute` instead of calling
    the real tool. Otherwise call the tool and pass its result to
    :meth:`set_result` before leaving the context.
    """

    def __init__(self, run: _DynamicToolRun) -> None:
        self._run = run

    @property
    def name(self) -> str:
        return self._run.name

    @property
    def passthrough(self) -> bool:
        return self._run.passthrough

    @property
    def substituted(self) -> bool:
        return self._run.substituted

    def substitute(self) -> JsonValue | None:
        return self._run.substitute()

    def set_result(self, value: Any) -> None:
        self._run.set_result(value)


class _DynamicToolRun:
    def __init__(
        self,
        *,
        name: str,
        arguments: Any,
        replay_policy: ReplayPolicy,
        serializer: Serializer | None,
    ) -> None:
        self.name = name
        self.replay = active_replay()
        self.session: RecordingSession | None = None
        self.call: ToolCall | None = None
        self.decision: ReplayDecision | None = None
        self._result: JsonValue = None
        self._has_result = False
        self._serializer = serializer

        if self.replay is None and active_recorder() is None:
            return

        if self.replay is not None:
            self.decision = self.replay.before_tool(
                name=name,
                input=to_json_value(arguments, serializer=serializer),
            )
            return

        session = active_recorder()
        if session is None:  # pragma: no cover - defensive
            return
        self.session = session
        self.call = session.record_tool_call(
            name=name,
            input=arguments,
            replay_policy=replay_policy,
        )
        session.push_scope(self.call.id)

    @property
    def passthrough(self) -> bool:
        return self.replay is None and self.session is None

    @property
    def substituted(self) -> bool:
        return self.decision is not None and not self.decision.execute

    def substitute(self) -> JsonValue | None:
        if self.decision is None:
            raise RuntimeError("no replay decision to substitute")
        return self.decision.value

    def set_result(self, value: Any) -> None:
        if self.session is not None:
            self._result = self.session.to_json(value)
        else:
            self._result = to_json_value(value, serializer=self._serializer)
        self._has_result = True

    def record_success(self) -> None:
        if self.replay is not None and self.decision is not None:
            if self.decision.execute and self._has_result:
                call_event_id = self.decision.matched.call_event_id
                if call_event_id is None:
                    raise RuntimeError("executed replay call has no event ID")
                self.replay.record_execution_success(
                    call_event_id,
                    self._result,
                )
            return
        if self.session is None or self.call is None:
            return
        output = self._result if self._has_result else None
        self.session.record_tool_result(self.call, output)

    def record_failure(self, exc: BaseException) -> None:
        if self.replay is not None and self.decision is not None:
            if not self.decision.execute:
                return
            call_event_id = self.decision.matched.call_event_id
            if call_event_id is None:
                raise RuntimeError("executed replay call has no event ID")
            self.replay.record_execution_failure(call_event_id, exc)
            return
        if self.session is None or self.call is None:
            return
        self.session.record_tool_failure(self.call, exc)

    def close(self) -> None:
        if self.session is None or self.call is None:
            return
        self.session.pop_scope()


@contextmanager
def trace_tool_call(
    *,
    name: str,
    arguments: Any,
    replay_policy: ReplayPolicy = ReplayPolicy.FROZEN,
    serializer: Serializer | None = None,
) -> Iterator[DynamicToolCall]:
    """Record or replay a tool call whose name is supplied at runtime.

    Outside recording and replay the block runs unchanged. During frozen replay
    a recorded result is available through ``call.substituted`` and
    ``call.substitute()``; the block should not execute the real tool.
    """
    if not isinstance(name, str) or not name:
        raise ValueError("tool name must be a non-empty string")
    run = _DynamicToolRun(
        name=name,
        arguments=arguments,
        replay_policy=replay_policy,
        serializer=serializer,
    )
    handle = DynamicToolCall(run)
    if run.passthrough or run.substituted:
        yield handle
        return

    try:
        yield handle
    except BaseException as exc:
        run.record_failure(exc)
        raise
    else:
        run.record_success()
    finally:
        run.close()
