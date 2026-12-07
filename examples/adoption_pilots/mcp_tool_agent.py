"""Offline MCP-like refund agent with an argument regression."""

from __future__ import annotations

import asyncio
from pathlib import Path

from stepfork import record
from stepfork.integrations.mcp import (
    MCPFixture,
    MCPFixtureResponse,
    MCPFixtureServer,
    MCPToolSchema,
    traced_mcp_client,
)


def fixture() -> MCPFixture:
    return MCPFixture(
        tools=[
            MCPToolSchema(
                name="issue_refund",
                input_schema={
                    "type": "object",
                    "properties": {
                        "order_id": {"type": "string"},
                        "amount_cents": {"type": "integer"},
                    },
                    "required": ["order_id", "amount_cents"],
                },
            )
        ],
        responses={
            "issue_refund": [
                MCPFixtureResponse(output={"accepted": True, "refund_id": "RF-18"})
            ]
        },
    )


async def run_refund(*, amount_cents: int, trace_path: Path) -> dict[str, object]:
    server = MCPFixtureServer(fixture())
    client = traced_mcp_client(server)
    async with record(
        "adoption-mcp-refund", output=trace_path, run_input={"order_id": "O-18"}
    ) as session:
        await client.list_tools()
        response = await client.call_tool(
            "issue_refund", {"order_id": "O-18", "amount_cents": amount_cents}
        )
        output = {"status": "submitted", "refund_id": response["refund_id"]}
        session.set_output(output)
    return output


def main() -> None:
    trace_path = Path("/tmp/stepfork-mcp-adoption.sftrace")
    result = asyncio.run(run_refund(amount_cents=250000, trace_path=trace_path))
    print(f"Regressed agent output: {result}")
    print(f"Recorded tool call at: {trace_path}")
    print("Regression: expected amount_cents=2500; buggy agent sends 250000.")


if __name__ == "__main__":
    main()
