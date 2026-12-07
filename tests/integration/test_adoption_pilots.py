from __future__ import annotations

import asyncio
import sys
from pathlib import Path
from typing import Any

from stepfork import ReplaySession, Trace
from stepfork.evaluation import EvaluationSpec, evaluate_observation
from stepfork.evaluation.observation import observation_from_trace
from stepfork.integrations.mcp import (
    MCP_LIST_TOOLS_NAME,
    MCPFixtureServer,
    traced_mcp_client,
)
from stepfork.trace import read_and_validate_evidence_manifest


def _load_pilots() -> tuple[Any, Any, Any]:
    repo_root = Path(__file__).resolve().parents[2]
    if str(repo_root) not in sys.path:
        sys.path.insert(0, str(repo_root))
    from examples.adoption_pilots.mcp_tool_agent import fixture, run_refund
    from examples.adoption_pilots.rag_application import run_policy_answer

    return fixture, run_refund, run_policy_answer


def test_mcp_refund_argument_regression_is_detected_and_fixed_case_passes(
    tmp_path: Path,
) -> None:
    fixture, run_refund, _ = _load_pilots()
    spec = EvaluationSpec.model_validate(
        {
            "name": "refund amount and outcome",
            "output": {"subset": {"status": "submitted", "refund_id": "RF-18"}},
            "trajectory": {
                "sequence": [MCP_LIST_TOOLS_NAME, "issue_refund"],
                "arguments": [
                    {
                        "name": "issue_refund",
                        "value": {"order_id": "O-18", "amount_cents": 2500},
                    }
                ],
            },
        }
    )
    buggy_path = tmp_path / "mcp-buggy.sftrace"
    fixed_path = tmp_path / "mcp-fixed.sftrace"
    assert asyncio.run(run_refund(amount_cents=250000, trace_path=buggy_path)) == {
        "status": "submitted",
        "refund_id": "RF-18",
    }
    asyncio.run(run_refund(amount_cents=2500, trace_path=fixed_path))
    buggy = evaluate_observation(observation_from_trace(Trace.load(buggy_path)), spec)
    fixed = evaluate_observation(observation_from_trace(Trace.load(fixed_path)), spec)
    assert not buggy.passed
    assert fixed.passed

    # Frozen replay substitutes the calls without consuming fixture-server responses.
    replay_server = MCPFixtureServer(fixture())

    async def replay_mcp() -> tuple[object, object]:
        async with ReplaySession.from_trace(fixed_path) as replay:
            client = traced_mcp_client(replay_server)
            tools = await client.list_tools()
            response = await client.call_tool(
                "issue_refund", {"order_id": "O-18", "amount_cents": 2500}
            )
            replay.verify_complete()
        return tools, response

    tools, response = asyncio.run(replay_mcp())
    assert tools
    assert response == {"accepted": True, "refund_id": "RF-18"}
    assert replay_server._cursor == {}


def test_rag_stale_policy_citation_regression_is_detected_and_fixed_case_passes(
    tmp_path: Path,
) -> None:
    _, _, run_policy_answer = _load_pilots()
    spec = EvaluationSpec.model_validate(
        {
            "name": "latest policy with provenance",
            "output": {
                "subset": {
                    "answer": "Eligible returns are accepted within 45 days.",
                    "citation": "refund-policy-2026",
                }
            },
            "trajectory": {"sequence": ["search_refund_policy"]},
            "retrieval": {
                "required_evidence": True,
                "min_records": 1,
                "min_items": 1,
                "required_document_ids": ["refund-policy-2026"],
            },
        }
    )
    buggy_path = tmp_path / "rag-buggy.sftrace"
    fixed_path = tmp_path / "rag-fixed.sftrace"
    buggy_output = run_policy_answer(buggy=True, trace_path=buggy_path)
    fixed_output = run_policy_answer(buggy=False, trace_path=fixed_path)
    assert buggy_output["citation"] == "refund-policy-2024"
    assert fixed_output["citation"] == "refund-policy-2026"

    buggy_trace = Trace.load(buggy_path)
    fixed_trace = Trace.load(fixed_path)
    buggy_evidence = read_and_validate_evidence_manifest(buggy_path, buggy_trace)
    fixed_evidence = read_and_validate_evidence_manifest(fixed_path, fixed_trace)
    assert buggy_evidence is not None
    assert fixed_evidence is not None
    buggy = evaluate_observation(
        observation_from_trace(buggy_trace, evidence=buggy_evidence), spec
    )
    fixed = evaluate_observation(
        observation_from_trace(fixed_trace, evidence=fixed_evidence), spec
    )
    assert not buggy.passed
    assert fixed.passed
