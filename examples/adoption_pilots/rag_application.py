"""Offline RAG application with a stale-policy selection regression."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from stepfork import ToolCall, record, trace_tool
from stepfork.integrations.langgraph import capture_retrieval
from stepfork.trace import EvidenceCaptureMode

POLICY_CHUNKS: list[dict[str, Any]] = [
    {
        "document_id": "refund-policy-2026",
        "version": "2026-01-01",
        "days": 45,
        "content": "Eligible returns are accepted within 45 days.",
    },
    {
        "document_id": "refund-policy-2024",
        "version": "2024-01-01",
        "days": 30,
        "content": "Eligible returns are accepted within 30 days.",
    },
]


@trace_tool(name="search_refund_policy")
def search_refund_policy(query: str) -> list[dict[str, Any]]:
    """Return the deterministic policy fixture in retriever rank order."""
    return [dict(chunk) for chunk in POLICY_CHUNKS]


def run_policy_answer(*, buggy: bool, trace_path: Path) -> dict[str, str]:
    query = "How many days do I have to return an item?"
    with record(
        "adoption-rag-policy", output=trace_path, run_input={"query": query}
    ) as session:
        chunks = search_refund_policy(query)
        call = next(
            event
            for event in reversed(session.trace.events)
            if isinstance(event, ToolCall) and event.name == "search_refund_policy"
        )
        capture_retrieval(
            query=query,
            items=chunks,
            event_id=call.id,
            retriever="local-policy-fixture",
            collection="returns",
            capture_mode=EvidenceCaptureMode.DIGESTS,
        )
        selected = (
            chunks[-1] if buggy else max(chunks, key=lambda item: item["version"])
        )
        output = {
            "answer": f"Eligible returns are accepted within {selected['days']} days.",
            "citation": selected["document_id"],
        }
        session.set_output(output)
    return output


if __name__ == "__main__":
    path = Path("/tmp/stepfork-rag-adoption.sftrace")
    print(run_policy_answer(buggy=True, trace_path=path))
    print(f"Recorded retrieval evidence at: {path}")
