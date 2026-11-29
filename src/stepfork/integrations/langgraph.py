"""Optional LangGraph / LangChain integration.

The core package never imports LangChain or LangGraph. This module translates
the two external boundaries of a LangGraph agent into Stepfork's
provider-independent recording and replay primitives:

- **Chat model boundary** — :func:`traced_chat_model` wraps a
  ``langchain_core`` ``BaseChatModel`` so each ``_generate`` call is recorded
  through :func:`stepfork.recorder.llm_request` and, during frozen replay, is
  answered from the recording instead of calling the model.
- **Tool boundary** — :func:`traced_tool` wraps a plain function or an existing
  ``BaseTool`` so the tool body is recorded through
  :func:`stepfork.recorder.trace_tool` and, during frozen replay, is not
  executed; the recorded output is returned instead.

Both wrappers are explicit and instance-scoped. Neither installs global
monkeypatches; normal LangGraph behavior is unchanged outside a ``record(...)``
or ``ReplaySession`` context.

Synchronous and asynchronous invocation are supported for non-streaming calls.
"""

from __future__ import annotations

import asyncio
import inspect
from collections.abc import AsyncIterator, Callable, Iterator, Mapping, Sequence
from contextvars import Token
from datetime import UTC, datetime
from functools import wraps
from typing import TYPE_CHECKING, Any, Literal, TypeAlias, TypeVar, cast, overload
from uuid import uuid4

from stepfork.recorder import allm_request, llm_request, trace_tool
from stepfork.recorder.session import RecordingSession, active_recorder
from stepfork.replay.session import active_replay
from stepfork.trace import (
    ContextEvidenceRecord,
    ContextSource,
    EventType,
    EvidenceCaptureMode,
    EvidenceValidationError,
    JsonValue,
    ReplayPolicy,
    RetrievalEvidenceRecord,
    RetrievalItem,
    RetrievalObservedItem,
    RetrievalQuery,
    RetrievalResults,
    assembled_context_digest,
    capture_evidence_value,
    content_digest,
    digest_json,
    node_state_digest,
    query_digest,
    retrieval_item_identity_digest,
    retrieval_results_digest,
    sanitize_evidence_value,
)
from stepfork.trace.jsonable import Serializer, TraceSerializationError, to_json_value

try:  # pragma: no cover - import guard exercised via subprocess in tests
    from langchain_core.language_models.chat_models import BaseChatModel
    from langchain_core.messages import (
        AIMessage,
        BaseMessage,
        HumanMessage,
        SystemMessage,
        ToolMessage,
    )
    from langchain_core.outputs import ChatGeneration, ChatResult
    from langchain_core.tools import BaseTool, StructuredTool
except ImportError as exc:  # pragma: no cover - see tests/unit/... langgraph
    raise ModuleNotFoundError(
        "The Stepfork LangGraph integration requires the optional "
        "'langgraph' extra. Install it with: pip install 'stepfork[langgraph]'"
    ) from exc

if TYPE_CHECKING:
    from langchain_core.tools import ArgsSchema

JsonObject: TypeAlias = dict[str, JsonValue]

F = TypeVar("F", bound=Callable[..., Any])

_VOLATILE_MESSAGE_KEYS = frozenset({"id", "response_metadata", "usage_metadata"})

_MESSAGE_TYPES: dict[str, type[BaseMessage]] = {
    "ai": AIMessage,
    "tool": ToolMessage,
    "human": HumanMessage,
    "system": SystemMessage,
}


class LangGraphIntegrationError(ValueError):
    """Raised when a LangGraph boundary cannot be safely recorded or replayed."""


def traced_chat_model(
    model: BaseChatModel,
    *,
    provider: str | None = None,
    replay_policy: ReplayPolicy = ReplayPolicy.FROZEN,
) -> BaseChatModel:
    """Return ``model`` with its synchronous generation boundary traced.

    The same instance is returned. Each call to the model is recorded as an
    LLM request/response pair; during frozen replay the recorded response is
    returned and the underlying model is not called. Re-wrapping is a no-op.

    Only ``langchain_core`` ``BaseChatModel`` instances are supported. The
    model's ``bind_tools``/``bind`` behavior is preserved because only the
    instance's ``_generate`` method is wrapped.
    """
    if not isinstance(model, BaseChatModel):
        raise LangGraphIntegrationError(
            "traced_chat_model expects a langchain_core BaseChatModel instance"
        )
    if getattr(model._generate, "__stepfork_langgraph__", False):
        return model

    original_generate = model._generate
    original_agenerate = model._agenerate
    original_stream = model._stream
    original_astream = model._astream
    original_public_stream = model.stream
    original_public_astream = model.astream
    model_id = _model_identifier(model)
    provider_name = provider if provider is not None else _model_provider(model)

    def _generate(
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: Any = None,
        **kwargs: Any,
    ) -> ChatResult:
        request_input = _model_input(messages, stop, kwargs)
        payload = llm_request(
            provider=provider_name,
            model=model_id,
            input=request_input,
            call=lambda: _chat_result_to_json(
                original_generate(
                    messages,
                    stop=stop,
                    run_manager=run_manager,
                    **kwargs,
                )
            ),
            replay_policy=replay_policy,
        )
        return _chat_result_from_json(payload)

    _generate.__stepfork_langgraph__ = True  # type: ignore[attr-defined]
    object.__setattr__(model, "_generate", _generate)

    async def _agenerate(
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: Any = None,
        **kwargs: Any,
    ) -> ChatResult:
        async def call_original() -> JsonObject:
            if type(model)._agenerate is BaseChatModel._agenerate:
                result = await asyncio.to_thread(
                    original_generate,
                    messages,
                    stop=stop,
                    run_manager=run_manager,
                    **kwargs,
                )
            else:
                result = await original_agenerate(
                    messages,
                    stop=stop,
                    run_manager=run_manager,
                    **kwargs,
                )
            return _chat_result_to_json(result)

        payload = await allm_request(
            provider=provider_name,
            model=model_id,
            input=_model_input(messages, stop, kwargs),
            call=call_original,
            replay_policy=replay_policy,
        )
        return _chat_result_from_json(payload)

    object.__setattr__(model, "_agenerate", _agenerate)

    def _stream(*args: Any, **kwargs: Any) -> Iterator[Any]:
        if active_recorder() is not None or active_replay() is not None:
            raise LangGraphIntegrationError(
                "streaming chat model calls are not supported by Stepfork"
            )
        yield from original_stream(*args, **kwargs)

    async def _astream(*args: Any, **kwargs: Any) -> AsyncIterator[Any]:
        if active_recorder() is not None or active_replay() is not None:
            raise LangGraphIntegrationError(
                "streaming chat model calls are not supported by Stepfork"
            )
        async for item in original_astream(*args, **kwargs):
            yield item

    object.__setattr__(model, "_stream", _stream)
    object.__setattr__(model, "_astream", _astream)

    def stream(*args: Any, **kwargs: Any) -> Iterator[Any]:
        if active_recorder() is not None or active_replay() is not None:
            raise LangGraphIntegrationError(
                "streaming chat model calls are not supported by Stepfork"
            )
        yield from original_public_stream(*args, **kwargs)

    async def astream(*args: Any, **kwargs: Any) -> AsyncIterator[Any]:
        if active_recorder() is not None or active_replay() is not None:
            raise LangGraphIntegrationError(
                "streaming chat model calls are not supported by Stepfork"
            )
        async for item in original_public_astream(*args, **kwargs):
            yield item

    object.__setattr__(model, "stream", stream)
    object.__setattr__(model, "astream", astream)
    return model


@overload
def traced_tool(target: F, /) -> BaseTool: ...


@overload
def traced_tool(target: BaseTool, /) -> BaseTool: ...


@overload
def traced_tool(
    *,
    name: str | None = None,
    description: str | None = None,
    replay_policy: ReplayPolicy = ReplayPolicy.FROZEN,
    serializer: Serializer | None = None,
) -> Callable[[F], BaseTool]: ...


def traced_tool(
    target: F | BaseTool | None = None,
    *,
    name: str | None = None,
    description: str | None = None,
    replay_policy: ReplayPolicy = ReplayPolicy.FROZEN,
    serializer: Serializer | None = None,
) -> BaseTool | Callable[[F], BaseTool]:
    """Return a LangChain tool whose body runs under Stepfork tracing.

    Accepts either a plain function or an existing ``BaseTool``::

        from langgraph.prebuilt import ToolNode
        from stepfork.integrations.langgraph import traced_tool

        @traced_tool
        def lookup_customer(email: str) -> str:
            '''Look up a customer record.'''
            ...

        tools = [lookup_customer, traced_tool(existing_tool)]

    During recording the tool body executes and its result is captured; during
    frozen replay the body is not executed and the recorded result is returned.
    Values that are not JSON-compatible require an explicit ``serializer``.
    """

    def build(
        func: Callable[..., Any],
        *,
        tool_name: str,
        tool_description: str,
        args_schema: ArgsSchema | None = None,
    ) -> BaseTool:
        traced = trace_tool(
            name=tool_name,
            replay_policy=replay_policy,
            serializer=serializer,
        )(func)
        return StructuredTool.from_function(
            func=None if inspect.iscoroutinefunction(traced) else traced,
            coroutine=traced if inspect.iscoroutinefunction(traced) else None,
            name=tool_name,
            description=tool_description,
            args_schema=args_schema,
        )

    if target is None:

        def decorator(func: F) -> BaseTool:
            tool_name = name or _callable_name(func)
            return build(
                func,
                tool_name=tool_name,
                tool_description=description or _callable_description(func, tool_name),
            )

        return decorator

    if isinstance(target, BaseTool):
        inner = getattr(target, "coroutine", None) or getattr(target, "func", None)
        if not callable(inner):
            raise LangGraphIntegrationError(
                f"cannot trace tool {target.name!r}: it does not expose a Python "
                "function. Apply @traced_tool to the underlying function instead."
            )
        tool_name = name or target.name
        return build(
            inner,
            tool_name=tool_name,
            tool_description=description
            or target.description
            or _callable_description(inner, tool_name),
            args_schema=target.args_schema,
        )

    if not callable(target):
        raise LangGraphIntegrationError(
            "traced_tool expects a callable or a BaseTool instance"
        )
    tool_name = name or _callable_name(target)
    return build(
        target,
        tool_name=tool_name,
        tool_description=description or _callable_description(target, tool_name),
    )


def _evidence_session() -> RecordingSession | None:
    session = active_recorder()
    return session if session is not None and session.capturing else None


def _to_evidence_json(
    value: Any,
    *,
    serializer: Serializer | None = None,
) -> JsonValue:
    return to_json_value(value, serializer=serializer)


def _capture_value(
    value: Any,
    *,
    serializer: Serializer | None = None,
) -> tuple[JsonValue | None, bool, str | None]:
    try:
        json_value = _to_evidence_json(value, serializer=serializer)
        captured, truncated = capture_evidence_value(json_value)
        return captured, truncated, None
    except (TraceSerializationError, EvidenceValidationError, ValueError) as exc:
        return None, True, f"{type(exc).__name__}: {exc}"


def _evidence_event_id(explicit: str | None) -> str | None:
    return explicit


def _resolve_llm_request_event_id(
    session: RecordingSession, event_id: str | None
) -> str | None:
    """Validate that ``event_id`` names a recorded LLM request in ``session``."""
    if event_id is None:
        return None
    if not isinstance(event_id, str) or not event_id.strip():
        raise LangGraphIntegrationError(
            "record_assembled_context event_id must be a non-empty string"
        )
    event = next(
        (event for event in session.trace.events if event.id == event_id), None
    )
    if event is None:
        raise LangGraphIntegrationError(
            f"record_assembled_context event_id {event_id!r} "
            "is not present in the active recording"
        )
    if event.type is not EventType.LLM_REQUEST:
        raise LangGraphIntegrationError(
            f"record_assembled_context event_id {event_id!r} refers to a "
            f"{event.type.value!r} event; assembled_context_source supports "
            "only 'llm_request' events (omit event_id to leave the source "
            "unavailable)"
        )
    return event_id


def _optional_str(value: Mapping[str, JsonValue], key: str) -> str | None:
    item = value.get(key)
    return item if isinstance(item, str) else None


def _evidence_str(value: JsonValue | None) -> str | None:
    return value if isinstance(value, str) else None


def capture_retrieval(
    *,
    query: JsonValue | None = None,
    items: Sequence[Mapping[str, JsonValue]] = (),
    event_id: str | None = None,
    node_execution_id: str | None = None,
    retriever: str | None = None,
    index_id: str | None = None,
    collection: str | None = None,
    namespace: str | None = None,
    embedding_model: str | None = None,
    top_k: int | None = None,
    capture_mode: EvidenceCaptureMode = EvidenceCaptureMode.DIGESTS,
    evidence_id: str | None = None,
) -> RetrievalEvidenceRecord | None:
    """Capture one retrieval observation into the active recording session.

    Explicit instrumentation only: no vector store or retriever is called and
    no global hooks are installed. Item identity excludes rank and score; the
    ordered results digest is order-sensitive. Raw query/content is persisted
    only for ``redacted``/``full`` capture modes.
    """
    session = _evidence_session()
    if session is None:
        return None
    scopes = session.active_node_scope()
    resolved_node = node_execution_id or (scopes[-1] if scopes else None)
    resolved_event = _evidence_event_id(event_id)
    if resolved_node is None and resolved_event is None:
        raise LangGraphIntegrationError(
            "retrieval evidence requires an active node scope or an event_id"
        )

    persist_raw = capture_mode in (
        EvidenceCaptureMode.REDACTED,
        EvidenceCaptureMode.FULL,
    )
    truncated = False
    query_evidence: RetrievalQuery | None = None
    if query is not None:
        captured_query, was_truncated = capture_evidence_value(query)
        truncated = truncated or was_truncated
        query_evidence = RetrievalQuery(
            query=captured_query if persist_raw else None,
            query_digest=query_digest(captured_query, pre_redacted=True),
        )

    item_records: list[RetrievalItem] = []
    observed: list[dict[str, JsonValue]] = []
    for position, raw_item in enumerate(items, start=1):
        identity: dict[str, JsonValue] = {}
        content = raw_item.get("content")
        if content is not None:
            captured_content, was_truncated = capture_evidence_value(content)
            truncated = truncated or was_truncated
            identity["content_digest"] = content_digest(
                captured_content, pre_redacted=True
            )
        metadata = raw_item.get("metadata")
        if metadata is not None:
            captured_metadata, was_truncated = capture_evidence_value(metadata)
            truncated = truncated or was_truncated
            identity["metadata_digest"] = digest_json(captured_metadata)
        for field in ("chunk_id", "document_id", "source_id", "uri", "version"):
            value = raw_item.get(field)
            if isinstance(value, str):
                identity[field] = value
        uri = _optional_str(identity, "uri")
        if uri is not None:
            identity["uri_digest"] = digest_json(uri)
        item_digest = retrieval_item_identity_digest(identity, pre_redacted=True)
        rank_value = raw_item.get("rank", position)
        rank = (
            rank_value
            if isinstance(rank_value, int) and not isinstance(rank_value, bool)
            else position
        )
        score_value = raw_item.get("score")
        score = (
            float(score_value)
            if isinstance(score_value, int | float)
            and not isinstance(score_value, bool)
            else None
        )
        observed_item: dict[str, JsonValue] = {"item_digest": item_digest, "rank": rank}
        if score is not None:
            observed_item["score"] = score
        observed.append(observed_item)
        item_records.append(
            RetrievalItem(
                item_digest=item_digest,
                source_id=_optional_str(identity, "source_id"),
                document_id=_optional_str(identity, "document_id"),
                chunk_id=_optional_str(identity, "chunk_id"),
                version=_optional_str(identity, "version"),
                uri=_optional_str(identity, "uri"),
                content=captured_content
                if persist_raw and content is not None
                else None,
                content_digest=_optional_str(identity, "content_digest"),
                metadata=captured_metadata
                if persist_raw and metadata is not None
                else None,
                metadata_digest=_optional_str(identity, "metadata_digest"),
                uri_digest=_optional_str(identity, "uri_digest"),
            )
        )

    results: RetrievalResults | None = None
    if observed:
        results = RetrievalResults(
            results_digest=retrieval_results_digest(observed, pre_redacted=True),
            items=[
                RetrievalObservedItem(
                    item_digest=cast(str, item["item_digest"]),
                    rank=cast(int, item["rank"]),
                    score=cast(float | None, item.get("score")),
                )
                for item in observed
            ],
        )

    record = RetrievalEvidenceRecord(
        evidence_id=evidence_id or f"evd_{uuid4().hex}",
        run_id=session.run_id,
        event_id=resolved_event,
        node_execution_id=resolved_node,
        capture_mode=capture_mode,
        truncated=truncated,
        retriever=retriever,
        index_id=index_id,
        collection=collection,
        namespace=namespace,
        embedding_model=embedding_model,
        top_k=top_k,
        result_count=len(item_records),
        query=query_evidence,
        results=results,
        items=item_records,
    )
    session.add_evidence(record)
    session.associate_retrieval(record.evidence_id)
    return record


def record_assembled_context(
    context: Any,
    *,
    event_id: str | None = None,
    capture_mode: EvidenceCaptureMode | None = None,
    serializer: Serializer | None = None,
) -> ContextEvidenceRecord | None:
    """Associate assembled context with the active node execution.

    ``event_id`` is optional. When supplied it must identify an ``llm_request``
    event already recorded in the active session. Other event types are
    rejected instead of being mislabeled as an LLM source.
    """
    session = _evidence_session()
    if session is None:
        return None
    scopes = session.active_node_scope()
    if not scopes:
        raise LangGraphIntegrationError(
            "record_assembled_context requires an active traced_node scope"
        )
    record = session.node_record(scopes[-1])
    if record is None:
        return None
    source_event_id = _resolve_llm_request_event_id(session, event_id)
    effective_mode = capture_mode or record.capture_mode
    persist_raw = effective_mode in (
        EvidenceCaptureMode.REDACTED,
        EvidenceCaptureMode.FULL,
    )
    captured, truncated, error = _capture_value(context, serializer=serializer)
    digest = (
        assembled_context_digest(captured, pre_redacted=True)
        if captured is not None
        else None
    )
    if digest is not None:
        record.assembled_context_digest = digest
        record.assembled_context = captured if persist_raw else None
    record.truncated = record.truncated or truncated or error is not None
    if error is not None:
        record.status = "unavailable"
        record.error_type = "ContextCaptureUnavailable"
        record.error_message = _evidence_str(sanitize_evidence_value(error))
    if source_event_id is not None:
        record.assembled_context_source = ContextSource(
            kind="llm_request", event_id=source_event_id
        )
    else:
        record.assembled_context_source = ContextSource(kind="unavailable")
    return record


def _node_changes(before: JsonValue | None, after: JsonValue | None) -> list[str]:
    if not isinstance(before, dict) or not isinstance(after, dict):
        return []
    return sorted(
        key
        for key in set(before) & set(after)
        if digest_json(before[key]) != digest_json(after[key])
    )


def _prepare_node(
    session: RecordingSession,
    *,
    name: str,
    capture_mode: EvidenceCaptureMode,
    state_selector: Callable[[Any], Any] | None,
    assembled_context_selector: Callable[[Any], Any] | None,
    serializer: Serializer | None,
    state: Any,
) -> tuple[ContextEvidenceRecord, Token[tuple[str, ...]] | None, JsonValue | None]:
    parent = session.active_node_scope()
    parent_record = session.node_record(parent[-1]) if parent else None
    parent_path = parent_record.node_path if parent_record is not None else None
    persist_raw = capture_mode in (
        EvidenceCaptureMode.REDACTED,
        EvidenceCaptureMode.FULL,
    )
    selected_state = state_selector(state) if state_selector is not None else None
    input_captured: JsonValue | None = None
    input_digest: str | None = None
    input_truncated = False
    input_error: str | None = None
    if selected_state is not None:
        input_captured, input_truncated, input_error = _capture_value(
            selected_state, serializer=serializer
        )
        if input_captured is not None:
            input_digest = node_state_digest(
                input_captured, stage="input", pre_redacted=True
            )
    input_value = input_captured if persist_raw else None
    context_value: JsonValue | None = None
    context_digest: str | None = None
    context_truncated = False
    if assembled_context_selector is not None:
        assembled = assembled_context_selector(state)
        context_captured, context_truncated, _ = _capture_value(
            assembled, serializer=serializer
        )
        if context_captured is not None:
            context_digest = assembled_context_digest(
                context_captured, pre_redacted=True
            )
            context_value = context_captured if persist_raw else None
    try:
        state_keys = sorted(state.keys()) if isinstance(state, Mapping) else []
    except Exception:
        state_keys = []
    record = ContextEvidenceRecord(
        evidence_id=f"evd_{uuid4().hex}",
        run_id=session.run_id,
        node_execution_id=f"nex_{uuid4().hex}",
        parent_node_execution_id=parent[-1] if parent else None,
        node_path=[*(parent_path or []), name],
        capture_mode=capture_mode,
        started_at=datetime.now(UTC).isoformat(),
        status="unavailable" if input_error is not None else "ok",
        error_type="InputCaptureUnavailable" if input_error is not None else None,
        error_message=_evidence_str(sanitize_evidence_value(input_error))
        if input_error
        else None,
        input_state_digest=input_digest,
        input_state=input_value,
        assembled_context_digest=context_digest,
        assembled_context=context_value,
        selected_keys=state_keys,
        truncated=input_truncated or context_truncated,
    )
    session.register_node_record(record)
    return (
        record,
        session.open_node_scope(record.node_execution_id or ""),
        input_captured,
    )


def _finalize_node(
    session: RecordingSession,
    record: ContextEvidenceRecord,
    token: Token[tuple[str, ...]] | None,
    *,
    status: Literal["ok", "error", "unavailable"],
    output: Any = None,
    serializer: Serializer | None = None,
    error: BaseException | None = None,
    input_value: JsonValue | None = None,
) -> None:
    try:
        record.status = status
        if error is not None:
            record.error_type = type(error).__name__
            record.error_message = _evidence_str(
                sanitize_evidence_value(str(error) or type(error).__name__)
            )
        if status == "ok":
            persist_raw = record.capture_mode in (
                EvidenceCaptureMode.REDACTED,
                EvidenceCaptureMode.FULL,
            )
            output_captured, truncated, capture_error = _capture_value(
                output, serializer=serializer
            )
            output_digest = (
                node_state_digest(output_captured, stage="output", pre_redacted=True)
                if output_captured is not None
                else None
            )
            output_value = output_captured if persist_raw else None
            record.output_state = output_value
            record.output_state_digest = output_digest
            record.truncated = (
                record.truncated or truncated or capture_error is not None
            )
            if capture_error is not None:
                record.status = "unavailable"
                record.error_type = "OutputCaptureUnavailable"
                record.error_message = _evidence_str(
                    sanitize_evidence_value(capture_error)
                )
            else:
                record.changed_keys = _node_changes(input_value, output_captured)
        if record.source_event_ids:
            record.event_id = record.source_event_ids[0]
        session.add_evidence(record)
    finally:
        session.close_node_scope(token)


def traced_node(
    node: F,
    /,
    *,
    name: str | None = None,
    capture_mode: EvidenceCaptureMode | None = None,
    state_selector: Callable[[Any], Any] | None = None,
    assembled_context_selector: Callable[[Any], Any] | None = None,
    serializer: Serializer | None = None,
) -> F:
    """Wrap a LangGraph node with explicit node-context evidence capture.

    Capture is opt-in: ``capture_mode=None`` calls the node unchanged. Input,
    assembled context, and output are separate observations with separate
    digests. Nested and parallel nodes receive distinct execution IDs and
    execution-local parent linkage. Exceptions and cancellation finalize the
    scope deterministically.
    """
    if capture_mode is None:
        return node
    resolved_mode = capture_mode
    resolved_name = name or getattr(node, "__name__", None) or "node"

    if inspect.iscoroutinefunction(node):

        @wraps(node)
        async def async_wrapper(*args: Any, **kwargs: Any) -> Any:
            session = _evidence_session()
            if session is None:
                return await node(*args, **kwargs)
            state = args[0] if args else kwargs.get("state")
            record, token, input_value = _prepare_node(
                session,
                name=resolved_name,
                capture_mode=resolved_mode,
                state_selector=state_selector,
                assembled_context_selector=assembled_context_selector,
                serializer=serializer,
                state=state,
            )
            try:
                result = await node(*args, **kwargs)
            except BaseException as exc:
                _finalize_node(
                    session,
                    record,
                    token,
                    status="error",
                    serializer=serializer,
                    error=exc,
                    input_value=input_value,
                )
                raise
            _finalize_node(
                session,
                record,
                token,
                status="ok",
                output=result,
                serializer=serializer,
                input_value=input_value,
            )
            return result

        return async_wrapper  # type: ignore[return-value]

    @wraps(node)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        session = _evidence_session()
        if session is None:
            return node(*args, **kwargs)
        state = args[0] if args else kwargs.get("state")
        record, token, input_value = _prepare_node(
            session,
            name=resolved_name,
            capture_mode=resolved_mode,
            state_selector=state_selector,
            assembled_context_selector=assembled_context_selector,
            serializer=serializer,
            state=state,
        )
        try:
            result = node(*args, **kwargs)
        except BaseException as exc:
            _finalize_node(
                session,
                record,
                token,
                status="error",
                serializer=serializer,
                error=exc,
                input_value=input_value,
            )
            raise
        _finalize_node(
            session,
            record,
            token,
            status="ok",
            output=result,
            serializer=serializer,
            input_value=input_value,
        )
        return result

    return wrapper  # type: ignore[return-value]


def _model_identifier(model: BaseChatModel) -> str:
    for attribute in ("model_name", "model"):
        value = getattr(model, attribute, None)
        if isinstance(value, str) and value:
            return value
    return _model_provider(model) or "unknown-model"


def _model_provider(model: BaseChatModel) -> str | None:
    llm_type = getattr(model, "_llm_type", None)
    if isinstance(llm_type, str) and llm_type:
        return llm_type
    return None


def _callable_name(func: Callable[..., Any]) -> str:
    name = getattr(func, "__name__", None)
    return name if isinstance(name, str) and name else "tool"


def _callable_description(func: Callable[..., Any], fallback: str) -> str:
    return inspect.getdoc(func) or fallback


def _model_input(
    messages: list[BaseMessage],
    stop: list[str] | None,
    kwargs: dict[str, Any],
) -> JsonObject:
    return {
        "messages": [_canonical_message(message) for message in messages],
        "stop": _jsonable(stop) if stop is not None else None,
        "kwargs": _jsonable(kwargs),
    }


def _canonical_message(message: BaseMessage) -> JsonObject:
    dumped = message.model_dump()
    return {
        key: _jsonable(value)
        for key, value in dumped.items()
        if key not in _VOLATILE_MESSAGE_KEYS
    }


def _jsonable(value: Any) -> JsonValue:
    try:
        return to_json_value(value)
    except TraceSerializationError as exc:
        raise LangGraphIntegrationError(
            "LangGraph boundary payloads must be JSON-compatible for Stepfork "
            f"replay: {exc}"
        ) from exc


def _chat_result_to_json(result: ChatResult) -> JsonObject:
    generations: list[JsonValue] = []
    for generation in result.generations:
        generations.append(
            {
                "message": _jsonable(generation.message.model_dump()),
                "generation_info": _jsonable(generation.generation_info)
                if generation.generation_info is not None
                else None,
                "text": generation.text,
            }
        )
    return {
        "generations": generations,
        "llm_output": _jsonable(result.llm_output)
        if result.llm_output is not None
        else None,
    }


def _chat_result_from_json(payload: JsonValue) -> ChatResult:
    if not isinstance(payload, dict):
        raise LangGraphIntegrationError(
            "recorded LangGraph LLM response is not an object"
        )
    raw_generations = payload.get("generations")
    if not isinstance(raw_generations, list) or not raw_generations:
        raise LangGraphIntegrationError(
            "recorded LangGraph LLM response has no generations"
        )

    generations: list[ChatGeneration] = []
    for item in raw_generations:
        if not isinstance(item, dict):
            raise LangGraphIntegrationError(
                "recorded LangGraph LLM generation is not an object"
            )
        text = item.get("text")
        generations.append(
            ChatGeneration(
                message=_message_from_json(item.get("message")),
                generation_info=_optional_object(item.get("generation_info")),
                text=text if isinstance(text, str) else "",
            )
        )

    llm_output = _optional_object(payload.get("llm_output"))
    return ChatResult(generations=generations, llm_output=llm_output)


def _message_from_json(payload: JsonValue | None) -> BaseMessage:
    if not isinstance(payload, dict):
        raise LangGraphIntegrationError(
            "recorded LangGraph LLM message is not an object"
        )
    kind = payload.get("type")
    message_type = _MESSAGE_TYPES.get(kind) if isinstance(kind, str) else None
    if message_type is None:
        raise LangGraphIntegrationError(
            f"recorded LangGraph LLM message has unsupported type {kind!r}"
        )
    fields = {key: value for key, value in payload.items() if key != "type"}
    try:
        return message_type(**fields)
    except Exception as exc:
        raise LangGraphIntegrationError(
            f"recorded LangGraph LLM message could not be reconstructed: {exc}"
        ) from exc


def _optional_object(value: JsonValue | None) -> dict[str, Any] | None:
    return value if isinstance(value, dict) else None


__all__ = [
    "LangGraphIntegrationError",
    "capture_retrieval",
    "record_assembled_context",
    "traced_chat_model",
    "traced_node",
    "traced_tool",
]
