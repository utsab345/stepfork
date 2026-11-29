"""Adversarial tests for fork provenance v2 and replay evidence."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from stepfork import ToolCall, Trace, record, trace_tool
from stepfork.cli.main import app
from stepfork.fork import ForkPoint, OverrideSpec, fork_trace, read_fork_provenance
from stepfork.replay import ReplaySession
from stepfork.trace import RunEnd, RunStart, RunStatus, ToolResult
from stepfork.trace.integrity import (
    IntegrityStatus,
    verify_bundle_integrity,
    write_bundle_integrity,
)
from stepfork.trace.storage import FORK_FILE, TraceStorageError

runner = CliRunner()


def build_trace() -> Trace:
    trace = Trace(agent_name="test-agent")
    start = trace.add(RunStart(input={"query": "test"}))
    call = trace.add(
        ToolCall(name="search", input={"q": "flights"}, parent_id=start.id)
    )
    result = trace.add(
        ToolResult(name="search", output={"count": 5}, parent_id=call.id)
    )
    trace.add(RunEnd(run_status=RunStatus.COMPLETED, parent_id=result.id))
    return trace


def save_trace(tmp_path: Path, name: str = "run.sftrace") -> Path:
    return build_trace().save(tmp_path / name, status=RunStatus.COMPLETED)


def fork_bundle(
    parent: Path,
    output: Path,
    *,
    step: int = 3,
    override_step: int = 2,
    output_value: dict[str, Any] | None = None,
) -> Path:
    result = fork_trace(
        parent,
        ForkPoint(event_id=None, step=step),
        overrides=[
            OverrideSpec(step=override_step, output=output_value or {"count": 99})
        ],
        output_path=output,
    )
    assert result.success, result.error_message
    assert result.forked_trace_path is not None
    return Path(result.forked_trace_path)


def test_tampered_fork_json_detected_by_integrity(tmp_path: Path) -> None:
    forked = fork_bundle(save_trace(tmp_path), tmp_path / "fork.sftrace")
    payload = json.loads((forked / FORK_FILE).read_text(encoding="utf-8"))
    payload["fork_info"]["overrides_applied"] = 999
    (forked / FORK_FILE).write_text(json.dumps(payload), encoding="utf-8", newline="")

    result = verify_bundle_integrity(forked)
    assert result.status is IntegrityStatus.MISMATCH
    assert any(issue.file == FORK_FILE for issue in result.issues)


def test_malformed_provenance_with_valid_integrity_is_not_trusted(
    tmp_path: Path,
) -> None:
    forked = fork_bundle(save_trace(tmp_path), tmp_path / "fork.sftrace")
    (forked / FORK_FILE).write_text("{not json", encoding="utf-8", newline="")
    write_bundle_integrity(forked)

    with pytest.raises(TraceStorageError):
        read_fork_provenance(forked)

    with ReplaySession.from_trace(forked, mode="frozen") as replay:
        replay.before_tool(name="search", input={"q": "flights"})
    assert replay.matched[0].evidence == "unavailable"


def test_unsupported_provenance_schema_with_valid_integrity_not_trusted(
    tmp_path: Path,
) -> None:
    forked = fork_bundle(save_trace(tmp_path), tmp_path / "fork.sftrace")
    payload = json.loads((forked / FORK_FILE).read_text(encoding="utf-8"))
    payload["schema_version"] = 999
    (forked / FORK_FILE).write_text(json.dumps(payload), encoding="utf-8", newline="")
    write_bundle_integrity(forked)

    with pytest.raises(TraceStorageError):
        read_fork_provenance(forked)

    with ReplaySession.from_trace(forked, mode="frozen") as replay:
        replay.before_tool(name="search", input={"q": "flights"})
    assert replay.matched[0].evidence == "unavailable"


def test_legacy_provenance_missing_detailed_digests(tmp_path: Path) -> None:
    parent = save_trace(tmp_path)
    forked = fork_bundle(parent, tmp_path / "fork.sftrace")
    legacy = {
        "fork_info": {
            "parent_trace_path": str(parent),
            "parent_run_id": Trace.load(parent).run_id,
            "fork_point_event_id": Trace.load(parent).events[2].id,
            "fork_point_step": 3,
            "fork_timestamp": "2025-01-01T00:00:00Z",
            "overrides_applied": 1,
        },
        "overridden_event_ids": [Trace.load(parent).events[2].id],
    }
    (forked / FORK_FILE).write_text(json.dumps(legacy), encoding="utf-8", newline="")
    write_bundle_integrity(forked)

    provenance = read_fork_provenance(forked)
    assert provenance is not None
    assert provenance.verification is not None
    assert provenance.verification.status == "legacy"
    assert provenance.override_records[0].original_output_digest is None
    assert provenance.override_records[0].replacement_output_digest is None

    with ReplaySession.from_trace(forked, mode="frozen") as replay:
        replay.before_tool(name="search", input={"q": "flights"})
        replay.verify_complete()
    assert replay.matched[0].evidence == "recorded"


def test_inconsistent_override_records_rejected(tmp_path: Path) -> None:
    forked = fork_bundle(save_trace(tmp_path), tmp_path / "fork.sftrace")
    payload = json.loads((forked / FORK_FILE).read_text(encoding="utf-8"))
    payload["override_records"].append(payload["override_records"][0])
    (forked / FORK_FILE).write_text(json.dumps(payload), encoding="utf-8", newline="")
    write_bundle_integrity(forked)

    with pytest.raises(TraceStorageError):
        read_fork_provenance(forked)


def test_missing_parent_bundle_does_not_block_provenance(tmp_path: Path) -> None:
    parent = save_trace(tmp_path)
    forked = fork_bundle(parent, tmp_path / "fork.sftrace")
    payload = json.loads((forked / FORK_FILE).read_text(encoding="utf-8"))
    payload["fork_info"]["parent_trace_path"] = str(tmp_path / "missing.sftrace")
    (forked / FORK_FILE).write_text(json.dumps(payload), encoding="utf-8", newline="")
    write_bundle_integrity(forked)

    provenance = read_fork_provenance(forked)
    assert provenance is not None
    assert provenance.verification is not None
    assert provenance.verification.status == "unavailable"
    assert (
        provenance.verification.reason
        == "parent bundle unavailable for digest verification"
    )

    with ReplaySession.from_trace(forked, mode="frozen") as replay:
        replay.before_tool(name="search", input={"q": "flights"})
        replay.verify_complete()
    assert replay.matched[0].evidence == "recorded"


def test_parent_bundle_digest_mismatch_not_silently_trusted_as_recorded(
    tmp_path: Path,
) -> None:
    forked = fork_bundle(save_trace(tmp_path), tmp_path / "fork.sftrace")
    payload = json.loads((forked / FORK_FILE).read_text(encoding="utf-8"))
    payload["fork_info"]["parent_bundle_digest"] = "0" * 64
    (forked / FORK_FILE).write_text(json.dumps(payload), encoding="utf-8", newline="")
    write_bundle_integrity(forked)

    provenance = read_fork_provenance(forked)
    assert provenance is not None
    assert provenance.verification is not None
    assert provenance.verification.status == "mismatch"
    assert provenance.verification.expected_digest == "0" * 64
    assert provenance.verification.actual_digest

    with ReplaySession.from_trace(forked, mode="frozen") as replay:
        replay.before_tool(name="search", input={"q": "flights"})
        replay.verify_complete()
    assert replay.matched[0].evidence == "unavailable"
    assert replay.matched[0].stale_reason
    assert "parent_bundle_digest_mismatch" in replay.matched[0].stale_reason
    assert replay.summary.unavailable_evidence_calls
    assert not replay.summary.potentially_stale_calls


@trace_tool(name="search")
def search(query: str) -> dict[str, object]:
    return {"query": query, "results": ["a"]}


@trace_tool(name="book")
def book(item: str) -> dict[str, object]:
    return {"item": item, "status": "ok"}


@trace_tool(name="confirm")
def confirm(item: str) -> dict[str, object]:
    return {"item": item, "confirmed": True}


def _record_multi(tmp_path: Path) -> Path:
    path = tmp_path / "multi.sftrace"
    with record("agent", output=path) as session:
        search("flights")
        book("a")
        confirm("a")
        session.set_output({"ok": True})
    return path


def test_multiple_overrides_and_multiple_stale_downstream(tmp_path: Path) -> None:
    base = _record_multi(tmp_path)
    forked = tmp_path / "fork.sftrace"
    result = fork_trace(
        base,
        ForkPoint(event_id=None, step=6),
        overrides=[
            OverrideSpec(step=2, output={"query": "flights", "results": ["x"]}),
            OverrideSpec(step=4, output={"item": "x", "status": "ok"}),
        ],
        output_path=forked,
    )
    assert result.success
    with ReplaySession.from_trace(forked, mode="frozen") as replay:
        search("flights")
        book("a")
        confirm("a")
        replay.verify_complete()
    assert [c.evidence for c in replay.matched] == [
        "recorded",
        "recorded",
        "potentially_stale",
    ]
    assert (
        sum(1 for c in replay.summary.matched if c.evidence == "potentially_stale") == 1
    )


def test_json_report_counts_unavailable_evidence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    base = _record_multi(tmp_path)
    forked = tmp_path / "fork.sftrace"
    result = fork_trace(
        base,
        ForkPoint(event_id=None, step=6),
        overrides=[OverrideSpec(step=2, output={"query": "flights", "results": ["x"]})],
        output_path=forked,
    )
    assert result.success
    (forked / FORK_FILE).write_text("{bad json", encoding="utf-8", newline="")
    write_bundle_integrity(forked)

    pkg = tmp_path / "advtarget"
    pkg.mkdir()
    (pkg / "__init__.py").write_text("", encoding="utf-8")
    (pkg / "targets.py").write_text(
        "from stepfork import trace_tool\n"
        "@trace_tool(name='search')\n"
        "def search(query: str):\n    return {'query': query, 'results': ['a']}\n"
        "@trace_tool(name='book')\n"
        "def book(item: str):\n    return {'item': item, 'status': 'ok'}\n"
        "@trace_tool(name='confirm')\n"
        "def confirm(item: str):\n    return {'item': item, 'confirmed': True}\n"
        "def run_agent():\n"
        "    search('flights'); book('a'); confirm('a')\n"
        "    return {'ok': True}\n",
        encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)
    monkeypatch.syspath_prepend(str(tmp_path))
    cli_result = runner.invoke(
        app,
        [
            "replay",
            str(forked),
            "--entrypoint",
            "advtarget.targets:run_agent",
            "--json",
        ],
        catch_exceptions=False,
    )
    assert cli_result.exit_code == 0
    payload = json.loads(cli_result.stdout)
    summary = payload["summary"]
    assert len(summary["unavailable_evidence_calls"]) == 3
    assert summary["potentially_stale_calls"] == []
    assert all(c["evidence"] != "recorded" for c in summary["matched"])


def test_live_replay_with_provenance_marks_freshly_executed(tmp_path: Path) -> None:
    base = _record_multi(tmp_path)
    forked = tmp_path / "fork.sftrace"
    result = fork_trace(
        base,
        ForkPoint(event_id=None, step=6),
        overrides=[OverrideSpec(step=2, output={"query": "flights", "results": ["x"]})],
        output_path=forked,
    )
    assert result.success

    with ReplaySession.from_trace(
        forked, mode="live", allow_live_tools={"search", "book", "confirm"}
    ) as replay:
        search("flights")
        book("a")
        confirm("a")
        replay.verify_complete()
    assert all(c.evidence == "freshly_executed" for c in replay.matched)


def test_parent_bundle_digest_verified_success(tmp_path: Path) -> None:
    forked = fork_bundle(save_trace(tmp_path), tmp_path / "fork.sftrace")
    provenance = read_fork_provenance(forked)
    assert provenance is not None
    assert provenance.verification is not None
    assert provenance.verification.status == "verified"

    with ReplaySession.from_trace(forked, mode="frozen") as replay:
        replay.before_tool(name="search", input={"q": "flights"})
        replay.verify_complete()
    assert replay.matched[0].evidence == "recorded"
    assert replay.summary.unavailable_evidence_calls == ()


def test_json_report_parent_bundle_digest_mismatch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    base = _record_multi(tmp_path)
    forked = tmp_path / "fork.sftrace"
    result = fork_trace(
        base,
        ForkPoint(event_id=None, step=6),
        overrides=[OverrideSpec(step=2, output={"query": "flights", "results": ["x"]})],
        output_path=forked,
    )
    assert result.success
    payload = json.loads((forked / FORK_FILE).read_text(encoding="utf-8"))
    payload["fork_info"]["parent_bundle_digest"] = "0" * 64
    (forked / FORK_FILE).write_text(json.dumps(payload), encoding="utf-8", newline="")
    write_bundle_integrity(forked)

    from typer.testing import CliRunner

    from stepfork.cli.main import app

    runner = CliRunner()
    pkg = tmp_path / "advtarget2"
    pkg.mkdir()
    (pkg / "__init__.py").write_text("", encoding="utf-8")
    (pkg / "targets.py").write_text(
        "from stepfork import trace_tool\n"
        "@trace_tool(name='search')\n"
        "def search(query: str):\n    return {'query': query, 'results': ['a']}\n"
        "@trace_tool(name='book')\n"
        "def book(item: str):\n    return {'item': item, 'status': 'ok'}\n"
        "@trace_tool(name='confirm')\n"
        "def confirm(item: str):\n    return {'item': item, 'confirmed': True}\n"
        "def run_agent():\n"
        "    search('flights'); book('a'); confirm('a')\n"
        "    return {'ok': True}\n",
        encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)
    monkeypatch.syspath_prepend(str(tmp_path))
    cli_result = runner.invoke(
        app,
        [
            "replay",
            str(forked),
            "--entrypoint",
            "advtarget2.targets:run_agent",
            "--json",
        ],
        catch_exceptions=False,
    )
    assert cli_result.exit_code == 0
    report = json.loads(cli_result.stdout)
    summary = report["summary"]
    verification = summary["provenance"]["parent_bundle_verification"]
    assert verification["status"] == "mismatch"
    assert verification["reason"] == "parent_bundle_digest_mismatch"
    assert len(summary["unavailable_evidence_calls"]) == 3
    assert summary["potentially_stale_calls"] == []
    assert all(c["evidence"] == "unavailable" for c in summary["matched"])
    assert all(
        "parent_bundle_digest_mismatch" in (c["stale_reason"] or "")
        for c in summary["matched"]
    )
