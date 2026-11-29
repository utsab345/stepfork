from __future__ import annotations

import json
from pathlib import Path

from typer.testing import CliRunner

from stepfork import ToolCall, Trace
from stepfork.cli.main import app
from stepfork.cli.replay import _summary_to_json
from stepfork.fork import ForkPoint, OverrideSpec, fork_trace
from stepfork.inspect import inspect_bundle
from stepfork.replay import ReplaySession
from stepfork.trace import (
    EvidenceManifest,
    RetrievalEvidenceRecord,
    RetrievalQuery,
    ToolResult,
    query_digest,
    write_evidence_manifest,
)
from stepfork.trace.integrity import INTEGRITY_FILE, write_bundle_integrity
from stepfork.trace.storage import EVIDENCE_FILE

runner = CliRunner()


def _bundle(tmp_path: Path) -> tuple[Path, str]:
    trace = Trace(agent_name="evidence-replay-agent")
    call = trace.add(ToolCall(name="first", input={"q": "a"}))
    trace.add(ToolResult(name="first", output={"v": 1}, parent_id=call.id))
    call = trace.add(ToolCall(name="second", input={"q": "b"}))
    result = trace.add(ToolResult(name="second", output={"v": 2}, parent_id=call.id))
    trace.add(ToolCall(name="fork-point", input={"q": "c"}))
    path = trace.save(tmp_path / "parent.sftrace")
    evidence = EvidenceManifest(
        records=[
            RetrievalEvidenceRecord(
                evidence_id="evd_historical",
                run_id=trace.run_id,
                event_id=result.id,
                query=RetrievalQuery(query="b", query_digest=query_digest("b")),
            )
        ]
    )
    write_evidence_manifest(path, evidence)
    write_bundle_integrity(path)
    return path, result.id


def test_replay_reports_evidence_as_historical_without_changing_frozen_calls(
    tmp_path: Path,
) -> None:
    path, event_id = _bundle(tmp_path)
    with ReplaySession.from_trace(path, mode="frozen") as replay:
        summary = replay.summary
    assert summary.total == 3
    assert summary.evidence_status == "recorded"
    assert len(summary.evidence) == 1
    assert summary.evidence[0].status == "historical"
    assert summary.evidence[0].event_id == event_id
    payload = _summary_to_json(summary)
    assert payload is not None
    assert payload["evidence_status"] == "recorded"
    assert payload["evidence"][0]["status"] == "historical"


def test_fork_override_marks_evidence_as_historical_overridden(tmp_path: Path) -> None:
    parent, event_id = _bundle(tmp_path)
    result = fork_trace(
        parent,
        ForkPoint(step=4, event_id=None),
        overrides=[OverrideSpec(step=3, output={"v": 99})],
        output_path=tmp_path / "fork.sftrace",
    )
    assert result.success, result.error_message
    fork = Path(result.forked_trace_path or "")

    with ReplaySession.from_trace(fork, mode="frozen") as replay:
        summary = replay.summary
    assert summary.evidence_status == "overridden"
    assert summary.evidence[0].status == "historical_overridden"
    assert summary.evidence[0].event_id == event_id

    inspection = inspect_bundle(fork)
    assert inspection.evidence_status == "overridden"
    assert inspection.evidence[0].status == "historical_overridden"

    cli = runner.invoke(app, ["inspect", str(fork), "--json"])
    assert cli.exit_code == 0
    payload = json.loads(cli.stdout)
    assert payload["evidence"][0]["status"] == "historical_overridden"
    assert (
        "Evidence (historical bundle observations)"
        in runner.invoke(app, ["inspect", str(fork)]).stdout
    )


def test_tampered_evidence_is_unavailable_in_replay_and_inspection(
    tmp_path: Path,
) -> None:
    path, _ = _bundle(tmp_path)
    payload = json.loads((path / EVIDENCE_FILE).read_text())
    payload["records"][0]["query"]["query"] = "changed"
    (path / EVIDENCE_FILE).write_text(json.dumps(payload) + "\n")

    with ReplaySession.from_trace(path, mode="frozen") as replay:
        assert replay.summary.evidence_status == "unavailable"
        assert replay.summary.evidence_error
    inspection = inspect_bundle(path)
    assert inspection.evidence_status == "unavailable"
    assert inspection.evidence_error


def test_unverified_legacy_bundle_with_evidence_is_unavailable(
    tmp_path: Path,
) -> None:
    path, _ = _bundle(tmp_path)
    (path / INTEGRITY_FILE).unlink()

    with ReplaySession.from_trace(path, mode="frozen") as replay:
        assert replay.summary.evidence_status == "unavailable"
        assert "unverified_legacy" in (replay.summary.evidence_error or "")

    inspection = inspect_bundle(path)
    assert inspection.evidence_status == "unavailable"
    assert "unverified_legacy" in (inspection.evidence_error or "")
    assert "Evidence error" in runner.invoke(app, ["inspect", str(path)]).stdout


def test_malformed_evidence_is_reported_in_human_inspect(tmp_path: Path) -> None:
    path, _ = _bundle(tmp_path)
    (path / EVIDENCE_FILE).write_text("{not json\n", encoding="utf-8")
    write_bundle_integrity(path)

    cli = runner.invoke(app, ["inspect", str(path)])
    assert cli.exit_code == 0
    assert "Evidence error" in cli.stdout
