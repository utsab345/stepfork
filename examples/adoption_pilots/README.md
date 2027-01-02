# Offline adoption pilots

Three practical regression examples use local deterministic fixtures and need no model key, paid API, GPU, external MCP process, or network connection.

## LangGraph: refund eligibility comparison

The existing [LangGraph triage agent](../langgraph_agent/README.md) contains a real graph, scripted local chat model, two tools, and a regression where the implementation inverts the refund eligibility comparison. The integration test records the buggy run, frozen-replays it without executing model/tool bodies, exports a regression test, then proves red on the bug and green on the fix.

```sh
uv run python examples/langgraph_agent/demo.py
uv run pytest tests/integration/test_langgraph_agent.py -q
```

## MCP: refund amount argument regression

[`mcp_tool_agent.py`](mcp_tool_agent.py) wraps a deterministic MCP-like fixture server. The regressed implementation sends 250000 cents instead of 2500; a deterministic trajectory check catches the wrong argument while the fixture response remains successful.

```sh
uv run python examples/adoption_pilots/mcp_tool_agent.py
uv run pytest tests/integration/test_adoption_pilots.py -q
```

## RAG: stale policy citation regression

[`rag_application.py`](rag_application.py) retrieves two local dated policy chunks and captures retrieval evidence. The buggy rank-selection returns a stale 2024 rule; the fixed application selects the newest applicable 2026 rule. The test checks answer, citation, and retrieval provenance.

Run the same test command above. The implementation uses the local LangGraph evidence adapter but no LangGraph graph or hosted retriever; the retriever itself is a deterministic fixture.

Each example is intentionally small. The MCP server implements only the local interface used by Stepfork and is not a live MCP server. The RAG corpus is synthetic. These are reproducible integration demonstrations, not production adoption claims.

## RAG policy applicability

Can a correct $125 answer cite the wrong policy? The [citation check](citation_support.py)
uses Stepfork's custom evaluator API for a single offline lookup. The fixture always
retrieves a bulletin supporting $125 on July 1. A second source also quotes $125
but may take effect on July 2. Requiring the second source's ID in the output and
retrieval accepts that future policy and rejects a valid citation to the bulletin.

The [integration tests](../../tests/integration/test_rag_citation_support.py) record
real `.sftrace` bundles with synthetic policy rows. The check matches the cited row
to its recorded item digest, then compares the amount and the half-open ISO
`YYYY-MM-DD` interval `[valid_from, valid_until)`. It accepts either applicable
source. Ambiguous versions, malformed values, or unreadable dates yield
`inconclusive`. The evaluator expects one retrieval call and one evidence record.
Check `report.passed` before accepting a run, since the numeric score excludes
unevaluated checks.

```sh
uv run pytest -q tests/integration/test_rag_citation_support.py
```

This example checks structured fields. It does not assess free-text entailment.
