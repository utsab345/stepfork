from __future__ import annotations

from pathlib import Path

from stepfork import record
from stepfork.trace import (
    ContextEvidenceRecord,
    ContextSource,
    EvidenceCaptureMode,
    RetrievalEvidenceRecord,
    RetrievalItem,
    RetrievalObservedItem,
    RetrievalQuery,
    RetrievalResults,
    assembled_context_digest,
    query_digest,
    read_and_validate_evidence_manifest,
    retrieval_item_identity_digest,
    retrieval_results_digest,
)
from stepfork.trace.storage import EVIDENCE_FILE


def test_recorder_associates_nested_events_and_persists_evidence(
    tmp_path: Path,
) -> None:
    output = tmp_path / "evidence.sftrace"
    item_digest = retrieval_item_identity_digest({"source_id": "kb", "chunk_id": "c1"})

    with record("evidence-agent", output=output) as session:
        parent = ContextEvidenceRecord(
            evidence_id="evd_parent",
            run_id=session.run_id,
            node_execution_id="nex_parent",
            capture_mode=EvidenceCaptureMode.DIGESTS,
            assembled_context_digest=assembled_context_digest({"prompt": "docs"}),
            assembled_context_source=ContextSource(kind="unavailable"),
        )
        child = ContextEvidenceRecord(
            evidence_id="evd_child",
            run_id=session.run_id,
            node_execution_id="nex_child",
            parent_node_execution_id="nex_parent",
            capture_mode=EvidenceCaptureMode.DIGESTS,
            node_path=["agent", "retrieve", "grade"],
        )
        session.register_node_record(parent)
        session.register_node_record(child)

        parent_scope = session.open_node_scope("nex_parent")
        search = session.record_tool_call(name="search", input={"q": "docs"})
        search_result = session.record_tool_result(search, {"ok": True})

        child_scope = session.open_node_scope("nex_child")
        llm = session.record_llm_request(model="fake-model", input={"q": "docs"})
        session.associate_retrieval("evd_retrieval")
        session.close_node_scope(child_scope)
        session.close_node_scope(parent_scope)

        retrieval = RetrievalEvidenceRecord(
            evidence_id="evd_retrieval",
            run_id=session.run_id,
            event_id=search.id,
            node_execution_id="nex_child",
            query=RetrievalQuery(query="docs", query_digest=query_digest("docs")),
            results=RetrievalResults(
                results_digest=retrieval_results_digest(
                    [{"item_digest": item_digest, "rank": 1}]
                ),
                items=[RetrievalObservedItem(item_digest=item_digest, rank=1)],
            ),
            items=[
                RetrievalItem(item_digest=item_digest, chunk_id="c1", source_id="kb")
            ],
        )
        parent.event_id = search.id
        child.event_id = llm.id
        session.add_evidence(parent)
        session.add_evidence(child)
        session.add_evidence(retrieval)

    assert (output / EVIDENCE_FILE).exists()
    manifest = read_and_validate_evidence_manifest(output, session.trace)
    assert manifest is not None
    records = {item.evidence_id: item for item in manifest.records}
    parent_record = records["evd_parent"]
    child_record = records["evd_child"]
    assert isinstance(parent_record, ContextEvidenceRecord)
    assert isinstance(child_record, ContextEvidenceRecord)
    assert parent_record.source_event_ids == [search.id, search_result.id, llm.id]
    assert child_record.source_event_ids == [llm.id]
    assert child_record.retrieval_evidence_ids == ["evd_retrieval"]
    assert parent_record.retrieval_evidence_ids == ["evd_retrieval"]
    assert parent_record.event_id == search.id
    assert child_record.event_id == llm.id
