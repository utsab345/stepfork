from __future__ import annotations

import json
from pathlib import Path

from stepfork import ToolCall, Trace
from stepfork.fork import ForkPoint, fork_trace, read_fork_provenance
from stepfork.trace import (
    ContextEvidenceRecord,
    EvidenceCaptureMode,
    EvidenceManifest,
    RetrievalEvidenceRecord,
    RetrievalQuery,
    ToolResult,
    assembled_context_digest,
    query_digest,
    read_and_validate_evidence_manifest,
    write_evidence_manifest,
)
from stepfork.trace.integrity import (
    IntegrityStatus,
    verify_bundle_integrity,
    write_bundle_integrity,
)
from stepfork.trace.storage import EVIDENCE_FILE, FORK_FILE


def _parent(tmp_path: Path) -> tuple[Trace, Path, str, str]:
    trace = Trace(agent_name="fork-agent")
    call = trace.add(ToolCall(name="search", input={"q": "before"}))
    trace.add(ToolResult(name="search", output={"ok": True}, parent_id=call.id))
    excluded = trace.add(ToolCall(name="book", input={"q": "after"}))
    path = trace.save(tmp_path / "parent.sftrace")
    return trace, path, call.id, excluded.id


def test_fork_copies_evidence_with_normalized_run_id_and_drops_excluded(
    tmp_path: Path,
) -> None:
    trace, parent, retained_event_id, excluded_event_id = _parent(tmp_path)
    evidence = EvidenceManifest(
        records=[
            RetrievalEvidenceRecord(
                evidence_id="evd_retained",
                run_id=trace.run_id,
                event_id=retained_event_id,
                capture_mode=EvidenceCaptureMode.REDACTED,
                query=RetrievalQuery(
                    query={"q": "before"}, query_digest=query_digest({"q": "before"})
                ),
            ),
            RetrievalEvidenceRecord(
                evidence_id="evd_dropped",
                run_id=trace.run_id,
                event_id=excluded_event_id,
                query=RetrievalQuery(query_digest=query_digest("after")),
            ),
            RetrievalEvidenceRecord(
                evidence_id="evd_node_only",
                run_id=trace.run_id,
                node_execution_id="nex_node_only",
                capture_mode=EvidenceCaptureMode.REDACTED,
                query=RetrievalQuery(
                    query={"q": "node-only"},
                    query_digest=query_digest({"q": "node-only"}),
                ),
            ),
            ContextEvidenceRecord(
                evidence_id="evd_context",
                run_id=trace.run_id,
                node_execution_id="nex_1",
                assembled_context_digest=assembled_context_digest({"prompt": "before"}),
                source_event_ids=[retained_event_id],
            ),
            ContextEvidenceRecord(
                evidence_id="evd_dangling",
                run_id=trace.run_id,
                node_execution_id="nex_2",
                source_event_ids=[retained_event_id, excluded_event_id],
            ),
        ]
    )
    write_evidence_manifest(parent, evidence)
    write_bundle_integrity(parent)

    result = fork_trace(
        parent,
        ForkPoint(event_id=retained_event_id, step=None),
        output_path=tmp_path / "fork.sftrace",
    )
    assert result.success, result.error_message
    forked_path = Path(result.forked_trace_path or "")
    forked_trace = Trace.load(forked_path)
    manifest = read_and_validate_evidence_manifest(forked_path, forked_trace)
    assert manifest is not None
    assert [item.evidence_id for item in manifest.records] == [
        "evd_retained",
        "evd_node_only",
        "evd_context",
    ]
    assert all(item.run_id == forked_trace.run_id for item in manifest.records)
    node_only = manifest.records[1]
    assert isinstance(node_only, RetrievalEvidenceRecord)
    assert node_only.event_id is None
    assert node_only.node_execution_id == "nex_node_only"
    context = manifest.records[2]
    assert isinstance(context, ContextEvidenceRecord)
    assert context.source_event_ids == [retained_event_id]

    payload = (forked_path / EVIDENCE_FILE).read_text()
    assert "fork_retention" not in payload
    assert "overridden_by_fork" not in payload
    assert json.loads(payload)["records"][0]["event_id"] == retained_event_id
    assert read_fork_provenance(forked_path) is not None

    status = verify_bundle_integrity(forked_path)
    assert status.status is IntegrityStatus.VERIFIED
    assert EVIDENCE_FILE in status.verified_files
    assert FORK_FILE in status.verified_files
