from __future__ import annotations

import importlib
import textwrap
from pathlib import Path
from typing import Any

import pytest

from stepfork import ToolCall, Trace, record, trace_tool
from stepfork.integrations.langgraph import capture_retrieval
from stepfork.replay import ReplaySession
from stepfork.trace import EvidenceCaptureMode, read_and_validate_evidence_manifest

TARGET = """
from stepfork import trace_tool

@trace_tool(name="search")
def search(query: str) -> dict[str, object]:
    return {"query": query, "results": ["changed"]}

def run_agent() -> dict[str, object]:
    return search("flights")
"""


@trace_tool(name="search")
def search(query: str) -> dict[str, object]:
    return {"query": query, "results": ["recorded"]}


def agent() -> dict[str, object]:
    return search("flights")


@pytest.mark.integration
def test_frozen_replay_stays_stable_with_evidence_when_source_changes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "evidence.sftrace"
    with record("evidence-agent", output=path) as session:
        output = agent()
        call = next(
            event
            for event in session.trace.events
            if isinstance(event, ToolCall) and event.name == "search"
        )
        evidence = capture_retrieval(
            query={"q": "flights"},
            items=[{"source_id": "kb", "chunk_id": "c1", "content": "recorded"}],
            event_id=call.id,
            capture_mode=EvidenceCaptureMode.DIGESTS,
        )
        assert evidence is not None
        session.set_output(output)

    assert output == {"query": "flights", "results": ["recorded"]}
    manifest = read_and_validate_evidence_manifest(path, Trace.load(path))
    assert manifest is not None
    assert manifest.records[0].event_id == call.id

    package = tmp_path / "evidence_replay_target"
    package.mkdir()
    (package / "__init__.py").write_text("", encoding="utf-8")
    (package / "targets.py").write_text(textwrap.dedent(TARGET), encoding="utf-8")
    monkeypatch.syspath_prepend(str(tmp_path))
    monkeypatch.chdir(tmp_path)
    target: Any = importlib.import_module("evidence_replay_target.targets")

    with ReplaySession.from_trace(path, mode="frozen") as replay:
        replayed = target.run_agent()
        replay.verify_complete()
        summary = replay.summary

    assert replayed == output
    assert summary.evidence_status == "recorded"
    assert summary.evidence[0].status == "historical"
