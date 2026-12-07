# MCP

Stepfork does not depend on an MCP SDK. The adapter wraps any object that
exposes two methods:

```python
list_tools() -> sequence of tool descriptors
call_tool(name, arguments) -> tool result
```

Methods may be synchronous or asynchronous. The wrapper records each call as a
normal Stepfork tool event, so MCP tests use the same frozen replay, diff,
baseline, minimization, and pytest-export workflows as every other dependency.

## Record and replay a client

```python
import asyncio

from stepfork import ReplaySession, record
from stepfork.integrations.mcp import traced_mcp_client


async def run(client, path):
    async with record("mcp-agent", output=path):
        traced = traced_mcp_client(client)
        tools = await traced.list_tools()
        answer = await traced.call_tool("weather", {"city": "Kathmandu"})
        return tools, answer


asyncio.run(run(real_client, "runs/mcp.sftrace"))


async def replay():
    async with ReplaySession.from_trace("runs/mcp.sftrace"):
        traced = traced_mcp_client(real_client)
        tools = await traced.list_tools()  # recorded, client not called
        answer = await traced.call_tool("weather", {"city": "Kathmandu"})


asyncio.run(replay())
```

During frozen replay neither `list_tools` nor `call_tool` reaches the wrapped
client. A call that does not match the recorded sequence raises
`RecordedDependencyError`; call `replay.verify_complete()` to assert that every
recorded call was consumed.

`list_tools` is recorded under the reserved tool name `mcp.list_tools`.
Replayed schemas are returned as camelCase dictionaries (`inputSchema`,
`outputSchema`) so offline code does not need an SDK type.

## Schema drift detection

The first `list_tools` call in a recording stores the normalized schema set as
a `state_change` event with key `mcp.tool_schemas`. Compare the captured schemas
in two traces to detect added, removed, or changed tools:

```python
from stepfork.integrations.mcp import diff_mcp_schema_traces

changes = diff_mcp_schema_traces("baseline.sftrace", "candidate.sftrace")
for change in changes:
    print(change.name, change.change, change.before_digest, change.after_digest)
```

Schemas are normalized to `name`, `description`, `input_schema`,
`output_schema`, and any additional MCP fields. Digests use canonical JSON, so
key ordering and formatting do not create false positives.

## Deterministic fixtures

An MCP fixture is a portable JSON file with a tool list and ordered responses
per tool. It requires no server and no network:

```json
{
  "schema_version": "0.1",
  "tools": [
    {
      "name": "weather",
      "description": "Current weather",
      "inputSchema": {"type": "object", "required": ["city"]}
    }
  ],
  "responses": {
    "weather": [
      {"output": {"temperature": 21}},
      {"error": "upstream unavailable", "error_type": "UpstreamError"},
      {"timeout": true}
    ]
  }
}
```

```python
import asyncio

from stepfork.integrations.mcp import MCPFixtureServer, load_mcp_fixtures

server = MCPFixtureServer(load_mcp_fixtures("fixtures/weather.json"))
print(asyncio.run(server.call_tool("weather", {"city": "Kathmandu"})))
```

Responses are consumed in order. An `error` raises `MCPToolError`; `timeout`
raises `MCPToolTimeout`; running out of responses raises `MCPToolError`. A
fixture can also be passed through `traced_mcp_client` to record a full trace
without a real MCP server.

`fixture_from_trace(trace)` builds a fixture skeleton from schemas captured in
an existing trace, and `fixture_digest(fixture)` returns a stable digest for
receipts and comparisons.

## Scope and limits

- The adapter observes explicit `list_tools` and `call_tool` calls on the
  wrapped client. Calls that bypass the wrapper are not recorded.
- Recording captures normalized JSON results, not SDK objects. Restore
  vendor-specific objects in your own code if an agent requires them.
- Streaming tool results, resources, prompts, and notifications are not
  modeled yet.
- Schema capture records the tool list at `list_tools` time; a server that
  changes schemas without another `list_tools` call is not detected.
- In-memory traces contain raw results until saved. Redaction is applied on
  save, as with every other trace boundary. See [Security](security.md).
