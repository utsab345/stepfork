"""Synthetic adoption pilot by DeepNeuron (AI-assisted, pending independent review).

The requested cap is $125 on July 1. Either applicable source may support
the answer. An expired source is insufficient even if it quotes $125 and
another retrieved row supports the answer. No benchmark labels are changed.
"""

from __future__ import annotations

from datetime import date
from functools import partial
from pathlib import Path

import pytest
from examples.adoption_pilots.citation_support import supports_cited_cap

from stepfork import ToolCall, record, trace_tool
from stepfork.evaluation import EvaluationSpec, evaluate_bundle
from stepfork.integrations.langgraph import capture_retrieval
from stepfork.trace import JsonValue

AS_OF = date(2026, 7, 1)
QUERY = f"What is the reimbursement cap on {AS_OF.isoformat()}?"
PINNED = EvaluationSpec.model_validate(
    {
        "name": "expected answer and retrieved citation",
        "output": {"subset": {"cap_cents": 12500, "citation": "policy"}},
        "retrieval": {"required_evidence": True, "required_document_ids": ["policy"]},
    }
)
SUPPORTED = EvaluationSpec.model_validate(
    {
        "name": "expected answer with an applicable source",
        "output": {"subset": {"cap_cents": 12500}},
        "retrieval": {"required_evidence": True},
        "custom": [{"name": "cited_cap"}],
    }
)


def _policy(
    doc: str,
    *,
    start: str = "2026-07-01",
    end: str = "2027-01-01",
    cap: int = 12500,
) -> dict[str, JsonValue]:
    return {
        "document_id": doc,
        "content": {"cap_cents": cap, "valid_from": start, "valid_until": end},
    }


@pytest.mark.parametrize(
    ("rows", "citation", "pinned", "expected"),
    [
        pytest.param(
            [_policy("policy")], "policy", True, "passed", id="effective-today"
        ),
        pytest.param(
            [_policy("policy", start="2026-07-02")],
            "policy",
            True,
            "failed",
            id="future",
        ),
        pytest.param(
            [_policy("policy", start="2026-01-01", end="2026-07-01")],
            "policy",
            True,
            "failed",
            id="expired-today",
        ),
        pytest.param(
            [_policy("policy", cap=9900)], "policy", True, "failed", id="wrong-cap"
        ),
        pytest.param(
            [_policy("policy", cap=-1)],
            "policy",
            True,
            "inconclusive",
            id="negative-cap",
        ),
        pytest.param(
            [_policy("policy", end="unknown")],
            "policy",
            True,
            "inconclusive",
            id="unresolved-date",
        ),
        pytest.param(
            [_policy("policy"), _policy("policy", cap=9900)],
            "policy",
            True,
            "inconclusive",
            id="ambiguous-id",
        ),
        pytest.param(
            [_policy("policy")], "bulletin", False, "passed", id="valid-alternative"
        ),
        pytest.param([_policy("policy")], "absent", False, "failed", id="unretrieved"),
        pytest.param(
            [_policy("other"), _policy("policy")],
            "policy",
            True,
            "passed",
            id="lower-ranked-citation",
        ),
    ],
)
def test_cited_policy_support(
    tmp_path: Path,
    rows: list[dict[str, JsonValue]],
    citation: str,
    pinned: bool,
    expected: str,
) -> None:
    path = tmp_path / "cap.sftrace"
    _record(path, rows, citation)
    assert evaluate_bundle(path, PINNED).passed is pinned
    report = evaluate_bundle(
        path, SUPPORTED, custom={"cited_cap": partial(supports_cited_cap, as_of=AS_OF)}
    )
    assert report.aggregate_status == expected
    assert report.passed is (expected == "passed")
    assert report.error_count == 0
    if expected == "inconclusive":
        # The scored checks all passed. Support is still unresolved.
        assert report.score == 1.0
        assert report.not_evaluated_count == 1


def test_same_id_different_recorded_content(tmp_path: Path) -> None:
    path = tmp_path / "mismatch.sftrace"
    _record(
        path,
        [_policy("policy")],
        "policy",
        evidence_rows=[_policy("policy", cap=9900), _policy("bulletin")],
    )
    assert evaluate_bundle(path, PINNED).passed
    report = evaluate_bundle(
        path, SUPPORTED, custom={"cited_cap": partial(supports_cited_cap, as_of=AS_OF)}
    )
    assert report.aggregate_status == "inconclusive"
    assert not report.passed


def _record(
    path: Path,
    rows: list[dict[str, JsonValue]],
    citation: str,
    *,
    evidence_rows: list[dict[str, JsonValue]] | None = None,
) -> None:
    @trace_tool(name="retrieve_caps")
    def retrieve_caps(query: str) -> list[dict[str, JsonValue]]:
        # Always include a valid alternative so the answer remains correct.
        return [*rows, _policy("bulletin")]

    with record("dated-cap", output=path, run_input={"query": QUERY}) as session:
        items = retrieve_caps(QUERY)
        (call,) = [e for e in session.trace.events if isinstance(e, ToolCall)]
        capture_retrieval(
            query=QUERY,
            items=items if evidence_rows is None else evidence_rows,
            event_id=call.id,
        )
        session.set_output({"cap_cents": 12500, "citation": citation})
