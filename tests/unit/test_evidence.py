from __future__ import annotations

import json
from pathlib import Path

import pytest

from stepfork import ToolCall, Trace
from stepfork.trace import (
    EvidenceManifest,
    LLMRequest,
    RetrievalEvidenceRecord,
    RetrievalItem,
    RetrievalObservedItem,
    RetrievalQuery,
    RetrievalResults,
    assembled_context_digest,
    query_digest,
    read_and_validate_evidence_manifest,
    read_evidence_manifest,
    retrieval_item_identity_digest,
    retrieval_results_digest,
    validate_bundle,
    verify_bundle_integrity,
    write_evidence_manifest,
)
from stepfork.trace.evidence import (
    ContextEvidenceRecord,
    ContextSource,
    EvidenceValidationError,
    content_digest,
)
from stepfork.trace.integrity import IntegrityStatus
from stepfork.trace.storage import EVIDENCE_FILE, TraceStorageError


def _trace(tmp_path: Path) -> tuple[Trace, Path]:
    trace = Trace(agent_name="demo-agent")
    trace.add(ToolCall(name="search", input={"q": "docs"}))
    trace.add(LLMRequest(model="fake", input={"q": "docs"}))
    path = trace.save(tmp_path / "demo.sftrace")
    return trace, path


def _retrieval_record(trace: Trace) -> RetrievalEvidenceRecord:
    item_identity = {
        "chunk_id": "chunk-1",
        "content_digest": content_digest("hello"),
        "document_id": "doc-1",
        "source_id": "kb",
        "version": "v1",
    }
    item_d = retrieval_item_identity_digest(item_identity)
    return RetrievalEvidenceRecord(
        evidence_id="evd_1",
        run_id=trace.run_id,
        event_id=trace.events[0].id,
        node_execution_id="nex_1",
        query=RetrievalQuery(query="what is x", query_digest=query_digest("what is x")),
        results=RetrievalResults(
            results_digest=retrieval_results_digest(
                [{"item_digest": item_d, "rank": 1}]
            ),
            items=[RetrievalObservedItem(item_digest=item_d, rank=1, score=0.9)],
        ),
        items=[
            RetrievalItem(
                item_digest=item_d,
                chunk_id="chunk-1",
                document_id="doc-1",
                source_id="kb",
                version="v1",
                content_digest=item_identity["content_digest"],
            )
        ],
    )


def test_evidence_manifest_round_trip(tmp_path: Path) -> None:
    trace, path = _trace(tmp_path)
    manifest = EvidenceManifest(records=[_retrieval_record(trace)])
    write_evidence_manifest(path, manifest)
    loaded = read_and_validate_evidence_manifest(path, trace)
    assert loaded is not None
    assert loaded.records[0].evidence_id == "evd_1"


def test_evidence_missing_sidecar_is_compatible(tmp_path: Path) -> None:
    trace, path = _trace(tmp_path)
    assert read_evidence_manifest(path) is None
    assert read_and_validate_evidence_manifest(path, trace) is None
    assert validate_bundle(path, strict=False).valid


def test_evidence_duplicate_ids_rejected() -> None:
    record = RetrievalEvidenceRecord(
        evidence_id="evd_dup",
        run_id="run_1",
        event_id="evt_1",
        query=RetrievalQuery(query_digest=query_digest("q")),
    )
    with pytest.raises(ValueError, match="duplicate evidence_id"):
        EvidenceManifest(records=[record, record.model_copy(deep=True)])


def test_evidence_invalid_event_reference_rejected(tmp_path: Path) -> None:
    trace, path = _trace(tmp_path)
    bad = _retrieval_record(trace).model_copy(update={"event_id": "evt_missing"})
    write_evidence_manifest(path, EvidenceManifest(records=[bad]))
    with pytest.raises(TraceStorageError, match="unknown event_id"):
        read_and_validate_evidence_manifest(path, trace)
    result = validate_bundle(path)
    assert not result.valid
    assert any(i.code == "invalid_evidence" for i in result.issues)


def test_evidence_run_id_mismatch_rejected(tmp_path: Path) -> None:
    trace, path = _trace(tmp_path)
    bad = _retrieval_record(trace).model_copy(update={"run_id": "run_other"})
    write_evidence_manifest(path, EvidenceManifest(records=[bad]))
    with pytest.raises(TraceStorageError, match="run_id"):
        read_and_validate_evidence_manifest(path, trace)


def test_evidence_integrity_unlisted_when_present(tmp_path: Path) -> None:
    trace, path = _trace(tmp_path)
    write_evidence_manifest(path, EvidenceManifest(records=[_retrieval_record(trace)]))
    result = verify_bundle_integrity(path)
    assert result.status is IntegrityStatus.MISMATCH
    assert any(i.code == "integrity_unlisted_file" for i in result.issues)


def test_evidence_tampering_detected_after_integrity_write(tmp_path: Path) -> None:
    trace, path = _trace(tmp_path)
    write_evidence_manifest(path, EvidenceManifest(records=[_retrieval_record(trace)]))
    from stepfork.trace.integrity import write_bundle_integrity

    write_bundle_integrity(path)
    assert verify_bundle_integrity(path).status is IntegrityStatus.VERIFIED
    payload = json.loads((path / EVIDENCE_FILE).read_text())
    payload["records"][0]["retriever"] = "tampered"
    (path / EVIDENCE_FILE).write_text(json.dumps(payload) + "\n")
    result = verify_bundle_integrity(path)
    assert result.status is IntegrityStatus.MISMATCH
    assert any(i.file == EVIDENCE_FILE for i in result.issues)


def test_digest_helpers_are_deterministic() -> None:
    q1 = query_digest({"q": "hello", "k": 3})
    q2 = query_digest({"k": 3, "q": "hello"})
    assert q1 == q2
    item = retrieval_item_identity_digest({"source_id": "s", "chunk_id": "c"})
    same_item = retrieval_item_identity_digest({"chunk_id": "c", "source_id": "s"})
    assert item == same_item
    r1 = retrieval_results_digest([{"item_digest": item, "rank": 1}])
    r2 = retrieval_results_digest([{"item_digest": item, "rank": 2}])
    assert r1 != r2
    c1 = assembled_context_digest({"messages": ["a", "b"]})
    c2 = assembled_context_digest({"messages": ["a", "b"]})
    assert c1 == c2


def test_digest_redacts_before_hashing() -> None:
    secret = "sk-secret1234567890"
    assert secret not in query_digest({"q": secret, "api_key": secret})
    assert secret not in assembled_context_digest({"prompt": secret, "api_key": secret})


def test_write_evidence_manifest_redacts_before_persistence(tmp_path: Path) -> None:
    trace, path = _trace(tmp_path)
    secret = "sk-secret1234567890"
    record = _retrieval_record(trace).model_copy(
        update={
            "query": RetrievalQuery(
                query={"q": secret, "api_key": secret},
                query_digest=query_digest({"q": secret, "api_key": secret}),
            )
        }
    )
    write_evidence_manifest(path, EvidenceManifest(records=[record]))
    persisted = (path / EVIDENCE_FILE).read_text()
    assert secret not in persisted
    loaded = read_and_validate_evidence_manifest(path, trace)
    assert loaded is not None


def test_evidence_size_limit_rejected(tmp_path: Path) -> None:
    trace, path = _trace(tmp_path)
    huge = "x" * 70_000
    record = _retrieval_record(trace)
    bad = record.model_copy(update={"retriever": huge})
    with pytest.raises(
        (EvidenceValidationError, ValueError), match="maximum string size"
    ):
        EvidenceManifest(records=[bad])
    # also reject oversized file on read
    (path / EVIDENCE_FILE).write_text("{" + " " * 5_000_001 + "}")
    with pytest.raises(TraceStorageError, match="exceeds maximum size"):
        read_evidence_manifest(path)


def test_context_evidence_references_validated(tmp_path: Path) -> None:
    trace, path = _trace(tmp_path)
    retrieval = _retrieval_record(trace)
    ctx = ContextEvidenceRecord(
        evidence_id="evd_ctx",
        run_id=trace.run_id,
        event_id=trace.events[0].id,
        node_execution_id="nex_ctx",
        assembled_context_digest=assembled_context_digest({"msg": "hi"}),
        assembled_context_source=ContextSource(
            kind="llm_request", event_id=trace.events[1].id
        ),
        source_event_ids=[trace.events[1].id],
        retrieval_evidence_ids=[retrieval.evidence_id],
    )
    manifest = EvidenceManifest(records=[retrieval, ctx])
    write_evidence_manifest(path, manifest)
    loaded = read_and_validate_evidence_manifest(path, trace)
    assert loaded is not None

    bad_ctx = ctx.model_copy(update={"retrieval_evidence_ids": ["evd_missing"]})
    write_evidence_manifest(path, EvidenceManifest(records=[retrieval, bad_ctx]))
    with pytest.raises(TraceStorageError, match="unknown retrieval_evidence_id"):
        read_and_validate_evidence_manifest(path, trace)

    bad_source = ctx.model_copy(
        update={
            "assembled_context_source": ContextSource(
                kind="llm_request", event_id="evt_missing"
            )
        }
    )
    write_evidence_manifest(path, EvidenceManifest(records=[retrieval, bad_source]))
    with pytest.raises(
        TraceStorageError, match=r"unknown assembled_context_source\.event_id"
    ):
        read_and_validate_evidence_manifest(path, trace)


def test_context_source_schema_rejects_unsupported_kind() -> None:
    with pytest.raises(ValueError, match="kind"):
        ContextSource.model_validate({"kind": "tool_call", "event_id": "evt_tool_call"})
    with pytest.raises(ValueError, match="kind"):
        ContextSource.model_validate({"kind": "llm_response", "event_id": "evt_llm"})


def test_context_source_round_trip_preserves_llm_request(tmp_path: Path) -> None:
    trace, path = _trace(tmp_path)
    retrieval = _retrieval_record(trace)
    ctx = ContextEvidenceRecord(
        evidence_id="evd_ctx",
        run_id=trace.run_id,
        event_id=trace.events[1].id,
        node_execution_id="nex_ctx",
        assembled_context_digest=assembled_context_digest({"msg": "hi"}),
        assembled_context_source=ContextSource(
            kind="llm_request", event_id=trace.events[1].id
        ),
        source_event_ids=[trace.events[1].id],
        retrieval_evidence_ids=[retrieval.evidence_id],
    )
    written = write_evidence_manifest(path, EvidenceManifest(records=[retrieval, ctx]))
    payload = json.loads(written.read_text(encoding="utf-8"))
    source = next(
        item["assembled_context_source"]
        for item in payload["records"]
        if item.get("kind") == "context"
    )
    assert source == {"kind": "llm_request", "event_id": trace.events[1].id}

    loaded = read_evidence_manifest(path)
    assert loaded is not None
    loaded_ctx = next(
        item for item in loaded.records if isinstance(item, ContextEvidenceRecord)
    )
    assert loaded_ctx.assembled_context_source == ctx.assembled_context_source
    assert loaded_ctx.source_event_ids == [trace.events[1].id]
