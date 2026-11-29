from __future__ import annotations

import asyncio
import json
import threading
from pathlib import Path
from typing import Any

import pytest

from stepfork import record
from stepfork.integrations.langgraph import (
    LangGraphIntegrationError,
    capture_retrieval,
    record_assembled_context,
    traced_node,
)
from stepfork.trace import (
    ContextEvidenceRecord,
    EvidenceCaptureMode,
    RetrievalEvidenceRecord,
    read_and_validate_evidence_manifest,
)
from stepfork.trace.storage import EVIDENCE_FILE

_SECRET = "sk-langgraph-secret-1234567890"


def _state_node(state: dict[str, Any]) -> dict[str, Any]:
    return {"q": state["q"].upper()}


async def _async_node(state: dict[str, Any]) -> dict[str, Any]:
    await asyncio.sleep(0)
    return {"q": state["q"].upper()}


def _failing_node(state: dict[str, Any]) -> dict[str, Any]:
    raise RuntimeError("node failed")


def test_traced_node_is_opt_in_and_records_digests(tmp_path: Path) -> None:
    output = tmp_path / "trace.sftrace"
    assert traced_node(_state_node, capture_mode=None) is _state_node
    with record("langgraph-agent", output=output) as session:
        wrapped = traced_node(
            _state_node,
            name="retrieve",
            capture_mode=EvidenceCaptureMode.DIGESTS,
            state_selector=lambda state: {"q": state["q"]},
            assembled_context_selector=lambda state: {"prompt": state["q"]},
        )
        assert wrapped({"q": "docs"}) == {"q": "DOCS"}
        node = session.evidence_records[0]
        assert isinstance(node, ContextEvidenceRecord)
        assert node.status == "ok"
        assert node.node_path == ["retrieve"]
        assert node.input_state is None
        assert node.input_state_digest is not None
        assert node.assembled_context is None
        assert node.assembled_context_digest is not None
        assert node.output_state is None
        assert node.output_state_digest is not None
        assert node.started_at is not None
        assert node.changed_keys == ["q"]
        assert session.active_node_scope() == ()

    manifest = read_and_validate_evidence_manifest(output, session.trace)
    assert manifest is not None
    assert _SECRET not in (output / "evidence.json").read_text()


def test_traced_node_redacted_mode_persists_sanitized_state(tmp_path: Path) -> None:
    with record("langgraph-agent", output=tmp_path / "redacted.sftrace") as session:
        wrapped = traced_node(
            _state_node,
            capture_mode=EvidenceCaptureMode.REDACTED,
            state_selector=lambda state: {"q": state["q"], "api_key": _SECRET},
        )
        wrapped({"q": "docs"})
        node = session.evidence_records[0]
        assert isinstance(node, ContextEvidenceRecord)
        assert isinstance(node.input_state, dict)
        assert _SECRET not in str(node.input_state)
        assert node.input_state["api_key"] == "[REDACTED]"
        assert node.output_state == {"q": "DOCS"}


def test_traced_node_error_finalizes_and_nesting_is_causal(tmp_path: Path) -> None:
    with record("langgraph-agent", output=tmp_path / "error.sftrace") as session:

        def parent_body(state: dict[str, Any]) -> dict[str, Any]:
            def child_body(child_state: dict[str, Any]) -> dict[str, Any]:
                return _failing_node(child_state)

            child = traced_node(
                child_body, name="child", capture_mode=EvidenceCaptureMode.DIGESTS
            )
            with pytest.raises(RuntimeError, match="node failed"):
                child(state)
            return {"q": "continued"}

        parent = traced_node(
            parent_body, name="parent", capture_mode=EvidenceCaptureMode.DIGESTS
        )
        parent({"q": "docs"})
        assert session.active_node_scope() == ()

    records = [
        item
        for item in session.evidence_records
        if isinstance(item, ContextEvidenceRecord)
    ]
    assert len(records) == 2
    child, finished_parent = records
    assert child.status == "error"
    assert child.error_type == "RuntimeError"
    assert child.parent_node_execution_id == finished_parent.node_execution_id
    assert child.node_path == ["parent", "child"]
    assert finished_parent.status == "ok"
    assert finished_parent.node_execution_id != child.node_execution_id

    with record("langgraph-agent", output=tmp_path / "repeat.sftrace") as repeated:
        wrapped = traced_node(_state_node, capture_mode=EvidenceCaptureMode.DIGESTS)
        wrapped({"q": "a"})
        wrapped({"q": "a"})
    ids = [item.node_execution_id for item in repeated.evidence_records]
    assert len(ids) == 2
    assert ids[0] != ids[1]


def test_async_traced_node_captures_and_parallel_events_stay_local(
    tmp_path: Path,
) -> None:
    with record("langgraph-agent", output=tmp_path / "async.sftrace") as session:
        wrapped = traced_node(_async_node, capture_mode=EvidenceCaptureMode.DIGESTS)

        async def run_one(label: str) -> None:
            def record_event(state: dict[str, Any]) -> dict[str, Any]:
                call = session.record_tool_call(name=label, input={})
                return {"event_id": call.id}

            traced = traced_node(
                record_event,
                name=label,
                capture_mode=EvidenceCaptureMode.DIGESTS,
            )
            traced({"label": label})

        asyncio.run(asyncio.wait_for(_runner(wrapped), timeout=5))
        asyncio.run(asyncio.wait_for(_parallel(run_one), timeout=5))

    records = [
        item
        for item in session.evidence_records
        if isinstance(item, ContextEvidenceRecord)
    ]
    assert len(records) == 3
    assert all(item.status == "ok" for item in records)
    for item in records:
        assert item.parent_node_execution_id is None
        if item.node_path == ["_async_node"]:
            continue
        assert item.event_id is not None
        assert len(item.source_event_ids) == 1


async def _runner(wrapped: Any) -> None:
    await wrapped({"q": "docs"})


async def _parallel(run_one: Any) -> None:
    await asyncio.gather(run_one("left"), run_one("right"))


def test_node_scope_does_not_propagate_to_new_os_threads(tmp_path: Path) -> None:
    from_thread: list[RetrievalEvidenceRecord | None] = []

    def thread_body(state: dict[str, Any]) -> dict[str, Any]:
        def worker() -> None:
            from_thread.append(
                capture_retrieval(
                    query={"q": "thread"},
                    items=[{"source_id": "kb", "chunk_id": "c1"}],
                )
            )

        thread = threading.Thread(target=worker)
        thread.start()
        thread.join()

        scoped = capture_retrieval(
            query={"q": "scoped"},
            items=[{"source_id": "kb", "chunk_id": "c1"}],
        )
        assert scoped is not None
        return {"q": state["q"].upper()}

    with record("langgraph-agent", output=tmp_path / "threads.sftrace") as session:
        wrapped = traced_node(
            thread_body, name="thread", capture_mode=EvidenceCaptureMode.DIGESTS
        )
        assert wrapped({"q": "docs"}) == {"q": "DOCS"}

    assert from_thread == [None]
    retrieval_records = [
        item
        for item in session.evidence_records
        if isinstance(item, RetrievalEvidenceRecord)
    ]
    assert len(retrieval_records) == 1
    node = next(
        item
        for item in session.evidence_records
        if isinstance(item, ContextEvidenceRecord)
    )
    assert node.retrieval_evidence_ids == [retrieval_records[0].evidence_id]


def test_capture_retrieval_separates_identity_from_order(tmp_path: Path) -> None:
    with record("langgraph-agent", output=tmp_path / "retrieval.sftrace") as session:
        node = traced_node(
            _state_node,
            name="retrieve",
            capture_mode=EvidenceCaptureMode.REDACTED,
        )

        def capture_body(state: dict[str, Any]) -> dict[str, Any]:
            first = capture_retrieval(
                query={"q": "docs", "api_key": _SECRET},
                items=[
                    {"source_id": "kb", "chunk_id": "c1", "content": "hello"},
                    {"source_id": "kb", "chunk_id": "c2", "content": "world"},
                ],
                retriever="fake",
            )
            second = capture_retrieval(
                items=[
                    {"source_id": "kb", "chunk_id": "c2", "content": "world"},
                    {"source_id": "kb", "chunk_id": "c1", "content": "hello"},
                ],
                retriever="fake",
            )
            assert first is not None and second is not None
            assert first.items[0].item_digest == second.items[1].item_digest
            assert first.results is not None and second.results is not None
            assert first.results.results_digest != second.results.results_digest
            assert _SECRET not in str(first.query)
            assert first.node_execution_id is not None
            return {"q": "done"}

        capture = traced_node(
            capture_body, name="capture", capture_mode=EvidenceCaptureMode.REDACTED
        )
        capture({"q": "docs"})
        node({"q": "docs"})
        retrieval_records = [
            item
            for item in session.evidence_records
            if isinstance(item, RetrievalEvidenceRecord)
        ]
        assert len(retrieval_records) == 2
        capture_record = next(
            item
            for item in session.evidence_records
            if isinstance(item, ContextEvidenceRecord) and item.node_path == ["capture"]
        )
        assert all(
            item.evidence_id in capture_record.retrieval_evidence_ids
            for item in retrieval_records
        )


def test_assembled_context_references_llm_request_event(tmp_path: Path) -> None:
    output = tmp_path / "llm-context.sftrace"
    request_ids: list[str] = []
    with record("langgraph-agent", output=output) as session:

        def context_body(state: dict[str, Any]) -> dict[str, Any]:
            request = session.record_llm_request(model="fake", input={"q": "docs"})
            request_ids.append(request.id)
            assembled = record_assembled_context(
                {"messages": ["docs"]}, event_id=request.id
            )
            assert assembled is not None
            return {"q": "done"}

        context_node = traced_node(
            context_body, name="context", capture_mode=EvidenceCaptureMode.DIGESTS
        )
        context_node({"q": "docs"})
        node = next(
            item
            for item in session.evidence_records
            if isinstance(item, ContextEvidenceRecord)
        )
        assert node.assembled_context_source is not None
        assert node.assembled_context_source.kind == "llm_request"
        assert node.assembled_context_source.event_id == request_ids[0]
        assert node.event_id == request_ids[0]
        assert node.source_event_ids == [request_ids[0]]
        assert node.assembled_context_digest is not None

    loaded = read_and_validate_evidence_manifest(output, session.trace)
    assert loaded is not None
    loaded_node = next(
        item for item in loaded.records if isinstance(item, ContextEvidenceRecord)
    )
    assert loaded_node.assembled_context_source is not None
    assert loaded_node.assembled_context_source.kind == "llm_request"
    assert loaded_node.assembled_context_source.event_id == request_ids[0]

    raw_text = (output / EVIDENCE_FILE).read_text(encoding="utf-8")
    payload = json.loads(raw_text)
    source = next(
        item["assembled_context_source"]
        for item in payload["records"]
        if item.get("kind") == "context"
    )
    assert source == {"kind": "llm_request", "event_id": request_ids[0]}
    assert '"kind": "tool_call"' not in raw_text


def test_assembled_context_rejects_tool_call_event_reference(tmp_path: Path) -> None:
    call_ids: list[str] = []
    with record("langgraph-agent", output=tmp_path / "tool-context.sftrace") as session:

        def context_body(state: dict[str, Any]) -> dict[str, Any]:
            call = session.record_tool_call(name="search", input={"q": "docs"})
            call_ids.append(call.id)
            with pytest.raises(LangGraphIntegrationError, match="supports only") as exc:
                record_assembled_context({"messages": ["docs"]}, event_id=call.id)
            assert "tool_call" in str(exc.value)
            active = session.node_record(session.active_node_scope()[-1])
            assert active is not None
            assert active.assembled_context_source is None
            assert active.assembled_context_digest is None
            assert active.status == "ok"
            return {"q": "done"}

        context_node = traced_node(
            context_body, name="context", capture_mode=EvidenceCaptureMode.DIGESTS
        )
        context_node({"q": "docs"})
        node = next(
            item
            for item in session.evidence_records
            if isinstance(item, ContextEvidenceRecord)
        )
        assert node.source_event_ids == [call_ids[0]]
        assert node.assembled_context_source is None


@pytest.mark.parametrize(
    ("event_id", "expected_message"),
    [
        ("evt_missing", "is not present in the active recording"),
        ("", "must be a non-empty string"),
        ("   ", "must be a non-empty string"),
    ],
)
def test_assembled_context_rejects_invalid_event_id(
    tmp_path: Path, event_id: str, expected_message: str
) -> None:
    with record(
        "langgraph-agent", output=tmp_path / "invalid-context.sftrace"
    ) as session:

        def context_body(state: dict[str, Any]) -> dict[str, Any]:
            with pytest.raises(LangGraphIntegrationError, match=expected_message):
                record_assembled_context({"messages": ["docs"]}, event_id=event_id)
            active = session.node_record(session.active_node_scope()[-1])
            assert active is not None
            assert active.assembled_context_source is None
            assert active.assembled_context_digest is None
            assert active.status == "ok"
            return {"q": "done"}

        context_node = traced_node(
            context_body, name="context", capture_mode=EvidenceCaptureMode.DIGESTS
        )
        context_node({"q": "docs"})


@pytest.mark.parametrize("event_kind", ["tool_result", "llm_response"])
def test_assembled_context_rejects_unsupported_event_types(
    tmp_path: Path, event_kind: str
) -> None:
    with record(
        "langgraph-agent", output=tmp_path / f"unsupported-{event_kind}.sftrace"
    ) as session:

        def context_body(state: dict[str, Any]) -> dict[str, Any]:
            event: Any
            if event_kind == "tool_result":
                call = session.record_tool_call(name="search", input={"q": "docs"})
                event = session.record_tool_result(call, {"ok": True})
            else:
                request = session.record_llm_request(model="fake", input={"q": "docs"})
                event = session.record_llm_response(request, {"ok": True})
            with pytest.raises(LangGraphIntegrationError, match="supports only") as exc:
                record_assembled_context({"messages": ["docs"]}, event_id=event.id)
            assert f"'{event_kind}'" in str(exc.value)
            active = session.node_record(session.active_node_scope()[-1])
            assert active is not None
            assert active.assembled_context_source is None
            assert active.assembled_context_digest is None
            assert active.status == "ok"
            return {"q": "done"}

        context_node = traced_node(
            context_body, name="context", capture_mode=EvidenceCaptureMode.DIGESTS
        )
        context_node({"q": "docs"})


def test_assembled_context_without_event_id_is_unavailable(tmp_path: Path) -> None:
    with record("langgraph-agent", output=tmp_path / "no-source.sftrace"):

        def context_body(state: dict[str, Any]) -> dict[str, Any]:
            assembled = record_assembled_context({"messages": ["docs"]})
            assert assembled is not None
            assert assembled.assembled_context_source is not None
            assert assembled.assembled_context_source.kind == "unavailable"
            assert assembled.assembled_context_source.event_id is None
            assert assembled.assembled_context_source.evidence_id is None
            assert assembled.assembled_context_digest is not None
            return {"q": "done"}

        context_node = traced_node(
            context_body, name="context", capture_mode=EvidenceCaptureMode.DIGESTS
        )
        context_node({"q": "docs"})


def test_assembled_context_requires_active_node_scope(tmp_path: Path) -> None:
    with record("langgraph-agent", output=tmp_path / "standalone.sftrace") as session:
        session.record_tool_call(name="search", input={"q": "docs"})
        with pytest.raises(LangGraphIntegrationError, match="active traced_node scope"):
            record_assembled_context({"messages": ["docs"]})
