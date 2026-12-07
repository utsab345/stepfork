from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

import pytest

from stepfork import ReplaySession, record
from stepfork.integrations.mcp import (
    MCP_FIXTURE_SCHEMA_VERSION,
    MCP_LIST_TOOLS_NAME,
    MCP_SCHEMAS_KEY,
    MCPError,
    MCPFixture,
    MCPFixtureResponse,
    MCPFixtureServer,
    MCPSchemaChange,
    MCPToolError,
    MCPToolSchema,
    MCPToolTimeout,
    compare_mcp_tool_schemas,
    diff_mcp_schema_traces,
    fixture_digest,
    fixture_from_trace,
    load_mcp_fixtures,
    normalize_mcp_tools,
    read_mcp_tool_schemas,
    traced_mcp_client,
)
from stepfork.replay import RecordedDependencyError
from stepfork.trace import StateChange, ToolCall, Trace

TOOLS = [
    {
        "name": "weather",
        "description": "Current weather",
        "inputSchema": {
            "type": "object",
            "properties": {"city": {"type": "string"}},
            "required": ["city"],
        },
    }
]


class FakeMCP:
    def __init__(self, *, fail: bool = False) -> None:
        self.calls: list[tuple[str, str, dict[str, Any]]] = []
        self.fail = fail

    async def list_tools(self) -> dict[str, Any]:
        self.calls.append(("list", "", {}))
        return {"tools": TOOLS}

    async def call_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        self.calls.append(("call", name, arguments))
        if self.fail:
            raise MCPToolError(name, "upstream unavailable", error_type="UpstreamError")
        return {"city": arguments["city"], "temperature": 21}


class SyncMCP:
    def list_tools(self) -> list[dict[str, Any]]:
        return TOOLS

    def call_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        return {"echo": arguments}


def test_record_and_replay_mcp_calls(tmp_path: Path) -> None:
    path = tmp_path / "mcp.sftrace"
    server = FakeMCP()

    async def scenario() -> None:
        async with record("mcp-agent", output=path) as session:
            client = traced_mcp_client(server)
            tools = await client.list_tools()
            assert tools["tools"][0]["name"] == "weather"
            result = await client.call_tool("weather", {"city": "Kathmandu"})
            session.set_output(result)

    asyncio.run(scenario())
    assert server.calls == [
        ("list", "", {}),
        ("call", "weather", {"city": "Kathmandu"}),
    ]

    trace = Trace.load(path)
    calls = [event for event in trace.events if isinstance(event, ToolCall)]
    assert [call.name for call in calls] == [MCP_LIST_TOOLS_NAME, "weather"]
    schemas = read_mcp_tool_schemas(trace)
    assert [schema.name for schema in schemas] == ["weather"]
    assert schemas[0].input_schema["required"] == ["city"]
    state_changes = [
        event
        for event in trace.events
        if isinstance(event, StateChange) and event.key == MCP_SCHEMAS_KEY
    ]
    assert len(state_changes) == 1

    replay_server = FakeMCP(fail=True)
    replay_server.calls.clear()

    async def replay_scenario() -> tuple[Any, Any]:
        async with ReplaySession.from_trace(path) as replay:
            client = traced_mcp_client(replay_server)
            replayed_tools = await client.list_tools()
            replayed_result = await client.call_tool("weather", {"city": "Kathmandu"})
            replay.verify_complete()
        return replayed_tools, replayed_result

    replayed_tools, replayed_result = asyncio.run(replay_scenario())
    assert replay_server.calls == []
    assert replayed_tools[0]["name"] == "weather"
    assert replayed_result == {"city": "Kathmandu", "temperature": 21}


def test_record_and_replay_mcp_error(tmp_path: Path) -> None:
    path = tmp_path / "mcp-error.sftrace"
    server = FakeMCP(fail=True)

    async def scenario() -> None:
        with pytest.raises(MCPToolError, match="upstream unavailable"):
            async with record("mcp-agent", output=path):
                client = traced_mcp_client(server)
                await client.call_tool("weather", {"city": "Kathmandu"})

    asyncio.run(scenario())

    replay_server = FakeMCP()
    replay_server.calls.clear()

    async def replay_scenario() -> None:
        async with ReplaySession.from_trace(path) as replay:
            client = traced_mcp_client(replay_server)
            with pytest.raises(RecordedDependencyError, match="UpstreamError"):
                await client.call_tool("weather", {"city": "Kathmandu"})
            replay.verify_complete()

    asyncio.run(replay_scenario())
    assert replay_server.calls == []


def test_sync_mcp_client_is_supported() -> None:
    async def scenario() -> dict[str, Any]:
        client = traced_mcp_client(SyncMCP())
        assert (await client.list_tools())[0]["name"] == "weather"
        result: dict[str, Any] = await client.call_tool("echo", {"v": 1})
        return result

    assert asyncio.run(scenario()) == {"echo": {"v": 1}}


def test_normalize_and_schema_diff() -> None:
    schemas = normalize_mcp_tools({"tools": TOOLS})
    assert isinstance(schemas[0], MCPToolSchema)
    assert schemas[0].digest == normalize_mcp_tools(TOOLS)[0].digest

    before = [
        MCPToolSchema(name="a", input_schema={"type": "object"}),
        MCPToolSchema(name="b", input_schema={"type": "object"}),
    ]
    after = [
        MCPToolSchema(
            name="a",
            input_schema={"type": "object", "required": ["x"]},
        ),
        MCPToolSchema(name="c", input_schema={"type": "object"}),
    ]
    changes = compare_mcp_tool_schemas(before, after)
    assert [change.model_dump() for change in changes] == [
        MCPSchemaChange(
            name="a",
            change="changed",
            before_digest=before[0].digest,
            after_digest=after[0].digest,
        ).model_dump(),
        MCPSchemaChange(
            name="b",
            change="removed",
            before_digest=before[1].digest,
        ).model_dump(),
        MCPSchemaChange(
            name="c",
            change="added",
            after_digest=after[1].digest,
        ).model_dump(),
    ]


def test_schema_diff_across_traces(tmp_path: Path) -> None:
    baseline = Trace(agent_name="agent")
    baseline.add(
        StateChange(
            key=MCP_SCHEMAS_KEY,
            after=[
                MCPToolSchema(name="a", input_schema={"type": "object"}).model_dump()
            ],
        )
    )
    candidate = Trace(agent_name="agent")
    candidate.add(
        StateChange(
            key=MCP_SCHEMAS_KEY,
            after=[
                MCPToolSchema(name="b", input_schema={"type": "object"}).model_dump()
            ],
        )
    )
    baseline_path = baseline.save(tmp_path / "a.sftrace")
    candidate_path = candidate.save(tmp_path / "b.sftrace")

    changes = diff_mcp_schema_traces(baseline_path, candidate_path)
    assert [(change.name, change.change) for change in changes] == [
        ("a", "removed"),
        ("b", "added"),
    ]


def test_fixture_server_sequence_errors_and_timeout() -> None:
    fixture = MCPFixture.model_validate(
        {
            "schema_version": MCP_FIXTURE_SCHEMA_VERSION,
            "tools": TOOLS,
            "responses": {
                "weather": [
                    {"output": {"temperature": 21}},
                    {"error": "upstream unavailable", "error_type": "UpstreamError"},
                    {"timeout": True},
                ]
            },
        }
    )
    server = MCPFixtureServer(fixture)

    async def scenario() -> None:
        assert (await server.list_tools())[0]["name"] == "weather"
        assert await server.call_tool("weather", {}) == {"temperature": 21}
        with pytest.raises(MCPToolError, match="upstream unavailable"):
            await server.call_tool("weather", {})
        with pytest.raises(MCPToolTimeout, match="timed out"):
            await server.call_tool("weather", {})
        with pytest.raises(MCPToolError, match="no remaining"):
            await server.call_tool("weather", {})
        with pytest.raises(MCPToolError, match="not present"):
            await server.call_tool("missing", {})

    asyncio.run(scenario())


def test_fixture_round_trip_and_digest(tmp_path: Path) -> None:
    fixture = MCPFixture.model_validate(
        {
            "tools": TOOLS,
            "responses": {"weather": [{"output": None}]},
        }
    )
    path = tmp_path / "mcp-fixture.json"
    path.write_text(fixture.model_dump_json())
    loaded = load_mcp_fixtures(path)
    assert loaded.tools[0].name == "weather"
    assert fixture_digest(loaded) == fixture_digest(fixture)

    async def scenario() -> None:
        server = MCPFixtureServer(loaded)
        assert await server.call_tool("weather", {}) is None

    asyncio.run(scenario())


def test_fixture_invalid_input(tmp_path: Path) -> None:
    invalid = tmp_path / "bad.json"
    invalid.write_text("{")
    with pytest.raises(MCPError, match="not valid JSON"):
        load_mcp_fixtures(invalid)

    non_object = tmp_path / "list.json"
    non_object.write_text(json.dumps([]))
    with pytest.raises(MCPError, match="must be a JSON object"):
        load_mcp_fixtures(non_object)

    with pytest.raises(MCPError, match="unable to read"):
        load_mcp_fixtures(tmp_path / "missing.json")


def test_fixture_from_trace(tmp_path: Path) -> None:
    trace = Trace(agent_name="agent")
    trace.add(
        StateChange(
            key=MCP_SCHEMAS_KEY,
            after=[MCPToolSchema(name="a", input_schema={}).model_dump()],
        )
    )
    path = trace.save(tmp_path / "a.sftrace")
    fixture = fixture_from_trace(Trace.load(path))
    assert [schema.name for schema in fixture.tools] == ["a"]


def test_mcp_recording_redacts_secrets_on_disk(tmp_path: Path) -> None:
    class SecretMCP:
        async def list_tools(self) -> list[dict[str, Any]]:
            return TOOLS

        async def call_tool(
            self, name: str, arguments: dict[str, Any]
        ) -> dict[str, Any]:
            return {"api_key": "sk-supersecret12345678", "ok": True}

    path = tmp_path / "secret.sftrace"

    async def scenario() -> None:
        async with record("secret-agent", output=path):
            await traced_mcp_client(SecretMCP()).call_tool("leak", {})

    asyncio.run(scenario())
    raw = (path / "events.jsonl").read_text()
    assert "sk-supersecret12345678" not in raw
    assert "[REDACTED]" in raw


def test_fixture_response_defaults() -> None:
    response = MCPFixtureResponse()
    assert response.output is None
    assert response.error is None
    assert response.timeout is False
