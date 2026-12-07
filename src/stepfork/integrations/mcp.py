"""Framework-independent MCP recording, replay, fixtures, and schema checks.

This module deliberately does not import an MCP SDK. Any object that exposes
``list_tools()`` and ``call_tool(name, arguments)`` -- synchronous or
asynchronous -- can be wrapped with :func:`traced_mcp_client`. Recorded tool
responses are replayed by the existing :class:`~stepfork.ReplaySession`, so MCP
tests use the same trace contract as every other dependency.
"""

from __future__ import annotations

import dataclasses
import inspect
import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, Literal, Protocol, cast

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, model_validator

from stepfork.recorder.dynamic import trace_tool_call
from stepfork.recorder.session import active_recorder
from stepfork.trace import JsonValue, ReplayPolicy, StateChange, Trace
from stepfork.trace.canonical import canonical_json_bytes
from stepfork.trace.hashing import hash_json
from stepfork.trace.jsonable import Serializer, to_json_value

MCP_SCHEMAS_KEY = "mcp.tool_schemas"
MCP_LIST_TOOLS_NAME = "mcp.list_tools"
MCP_FIXTURE_SCHEMA_VERSION = "0.1"


class MCPError(ValueError):
    """Base class for MCP integration errors."""


class MCPToolError(MCPError):
    """A tool call failed with a recorded or fixture error."""

    def __init__(
        self,
        name: str,
        message: str,
        *,
        error_type: str = "MCPToolError",
    ) -> None:
        self.name = name
        self.error_type = error_type
        self.message = message
        super().__init__(f"{name}: {error_type}: {message}")


class MCPToolTimeout(MCPToolError):
    """A tool call timed out according to a fixture or the server."""

    def __init__(self, name: str, message: str = "tool call timed out") -> None:
        super().__init__(name, message, error_type="MCPToolTimeout")


def _serialize_mcp_value(value: Any) -> Any:
    if hasattr(value, "model_dump"):
        return value.model_dump(mode="json", by_alias=True)
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return dataclasses.asdict(value)
    if hasattr(value, "__dict__"):
        return {
            key: item
            for key, item in vars(value).items()
            if not key.startswith("_") and not callable(item)
        }
    return value


def _to_json(value: Any, serializer: Serializer | None = None) -> JsonValue:
    return to_json_value(value, serializer=serializer or _serialize_mcp_value)


class MCPToolSchema(BaseModel):
    """Normalized MCP tool descriptor used for deterministic digests."""

    model_config = ConfigDict(extra="allow", populate_by_name=True)

    name: str = Field(min_length=1)
    description: str | None = None
    input_schema: dict[str, JsonValue] = Field(default_factory=dict)
    output_schema: dict[str, JsonValue] | None = None

    @model_validator(mode="before")
    @classmethod
    def _accept_mcp_aliases(cls, value: Any) -> Any:
        if not isinstance(value, dict):
            return value
        payload = dict(value)
        if "input_schema" not in payload and "inputSchema" in payload:
            payload["input_schema"] = payload.pop("inputSchema")
        if "output_schema" not in payload and "outputSchema" in payload:
            payload["output_schema"] = payload.pop("outputSchema")
        return payload

    @property
    def digest(self) -> str:
        """Stable SHA-256 digest of the normalized tool schema."""
        return hash_json(self.model_dump(mode="json", exclude_none=True))

    def to_mcp_dict(self) -> dict[str, JsonValue]:
        """Return a camelCase descriptor shaped like an MCP tool."""
        payload: dict[str, JsonValue] = {
            "name": self.name,
            "inputSchema": self.input_schema,
        }
        if self.description is not None:
            payload["description"] = self.description
        if self.output_schema is not None:
            payload["outputSchema"] = self.output_schema
        for key, value in (self.model_extra or {}).items():
            if key not in payload:
                payload[key] = cast(JsonValue, value)
        return payload


class MCPSchemaChange(BaseModel):
    """One added, removed, or changed MCP tool schema."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1)
    change: Literal["added", "removed", "changed"]
    before_digest: str | None = None
    after_digest: str | None = None


def normalize_mcp_tools(value: Any) -> list[MCPToolSchema]:
    """Normalize a ``list_tools`` result into typed schemas."""
    raw = value
    if hasattr(raw, "tools"):
        raw = raw.tools
    elif isinstance(raw, dict) and "tools" in raw:
        raw = raw["tools"]
    if raw is None:
        return []
    if not isinstance(raw, list | tuple):
        raise MCPError("list_tools must return a sequence of tool descriptors")
    schemas: list[MCPToolSchema] = []
    for item in raw:
        payload = _to_json(item, serializer=_serialize_mcp_value)
        if not isinstance(payload, dict):
            raise MCPError("each MCP tool descriptor must be a JSON object")
        schemas.append(MCPToolSchema.model_validate(payload))
    return schemas


def compare_mcp_tool_schemas(
    before: Sequence[MCPToolSchema],
    after: Sequence[MCPToolSchema],
) -> list[MCPSchemaChange]:
    """Return deterministic schema additions, removals, and modifications."""
    before_by_name = {schema.name: schema for schema in before}
    after_by_name = {schema.name: schema for schema in after}
    changes: list[MCPSchemaChange] = []
    for name in sorted(before_by_name.keys() | after_by_name.keys()):
        old = before_by_name.get(name)
        new = after_by_name.get(name)
        if old is None and new is not None:
            changes.append(
                MCPSchemaChange(
                    name=name,
                    change="added",
                    after_digest=new.digest,
                )
            )
        elif old is not None and new is None:
            changes.append(
                MCPSchemaChange(
                    name=name,
                    change="removed",
                    before_digest=old.digest,
                )
            )
        elif old is not None and new is not None and old.digest != new.digest:
            changes.append(
                MCPSchemaChange(
                    name=name,
                    change="changed",
                    before_digest=old.digest,
                    after_digest=new.digest,
                )
            )
    return changes


def capture_mcp_tool_schemas(
    schemas: Sequence[MCPToolSchema],
) -> list[MCPToolSchema]:
    """Record the observed tool schema set as a state change when recording."""
    recorder = active_recorder()
    if recorder is not None and recorder.capturing:
        recorder.record_state_change(
            key=MCP_SCHEMAS_KEY,
            after=[
                schema.model_dump(mode="json", exclude_none=True) for schema in schemas
            ],
        )
    return list(schemas)


def read_mcp_tool_schemas(trace: Trace) -> list[MCPToolSchema]:
    """Read the last captured MCP schema set from a trace, if present."""
    for event in reversed(trace.events):
        if not isinstance(event, StateChange) or event.key != MCP_SCHEMAS_KEY:
            continue
        payload = event.after
        if not isinstance(payload, list):
            return []
        return [
            MCPToolSchema.model_validate(item)
            for item in payload
            if isinstance(item, dict)
        ]
    return []


def diff_mcp_schema_traces(
    baseline: str | Path,
    candidate: str | Path,
) -> list[MCPSchemaChange]:
    """Compare captured MCP tool schemas in two trace bundles."""
    return compare_mcp_tool_schemas(
        read_mcp_tool_schemas(Trace.load(baseline)),
        read_mcp_tool_schemas(Trace.load(candidate)),
    )


class MCPClient(Protocol):
    """Duck-typed MCP client accepted by :func:`traced_mcp_client`."""

    def list_tools(self) -> Any: ...

    def call_tool(self, name: str, arguments: dict[str, Any]) -> Any: ...


async def _maybe_await(value: Any) -> Any:
    if inspect.isawaitable(value):
        return await value
    return value


class TracedMCPClient:
    """Wrap an MCP client so every tool call is recorded or replayed."""

    def __init__(
        self,
        client: MCPClient,
        *,
        replay_policy: ReplayPolicy = ReplayPolicy.FROZEN,
        serializer: Serializer | None = None,
    ) -> None:
        self.client = client
        self.replay_policy = replay_policy
        self.serializer = serializer

    async def list_tools(self) -> Any:
        with trace_tool_call(
            name=MCP_LIST_TOOLS_NAME,
            arguments={},
            replay_policy=self.replay_policy,
            serializer=self.serializer,
        ) as call:
            if call.substituted:
                return call.substitute()
            raw = await _maybe_await(self.client.list_tools())
            schemas = normalize_mcp_tools(raw)
            call.set_result([schema.to_mcp_dict() for schema in schemas])
        capture_mcp_tool_schemas(schemas)
        return raw

    async def call_tool(
        self,
        name: str,
        arguments: Mapping[str, Any] | None = None,
    ) -> Any:
        args = dict(arguments or {})
        with trace_tool_call(
            name=name,
            arguments=args,
            replay_policy=self.replay_policy,
            serializer=self.serializer,
        ) as call:
            if call.substituted:
                return call.substitute()
            result = await _maybe_await(self.client.call_tool(name, args))
            call.set_result(result)
            return result


def traced_mcp_client(
    client: MCPClient,
    *,
    replay_policy: ReplayPolicy = ReplayPolicy.FROZEN,
    serializer: Serializer | None = None,
) -> TracedMCPClient:
    """Return a recording/replaying wrapper around ``client``."""
    return TracedMCPClient(
        client,
        replay_policy=replay_policy,
        serializer=serializer,
    )


class MCPFixtureResponse(BaseModel):
    """One deterministic fixture response for an MCP tool call."""

    model_config = ConfigDict(extra="forbid")

    output: JsonValue = None
    error: str | None = None
    error_type: str = "MCPToolError"
    timeout: bool = False


class MCPFixture(BaseModel):
    """Portable MCP tool list and ordered per-tool responses."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal["0.1"] = "0.1"
    tools: list[MCPToolSchema] = Field(default_factory=list)
    responses: dict[str, list[MCPFixtureResponse]] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _validate_responses(self) -> MCPFixture:
        for name in self.responses:
            if not isinstance(name, str) or not name:
                raise ValueError("fixture response keys must be non-empty tool names")
        return self


_fixture_adapter: TypeAdapter[MCPFixture] = TypeAdapter(MCPFixture)


def load_mcp_fixtures(path: str | Path) -> MCPFixture:
    """Load and validate a deterministic MCP fixture file."""
    fixture_path = Path(path).expanduser()
    try:
        raw = fixture_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise MCPError(f"unable to read MCP fixture: {exc}") from exc
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise MCPError(f"MCP fixture is not valid JSON: {exc.msg}") from exc
    if not isinstance(payload, dict):
        raise MCPError("MCP fixture must be a JSON object")
    try:
        return _fixture_adapter.validate_python(payload)
    except ValueError as exc:
        raise MCPError(f"invalid MCP fixture: {exc}") from exc


class MCPFixtureServer:
    """Deterministic in-memory MCP-like server backed by a fixture."""

    def __init__(self, fixture: MCPFixture) -> None:
        self.fixture = fixture
        self._cursor: dict[str, int] = {}

    async def list_tools(self) -> list[dict[str, JsonValue]]:
        return [schema.to_mcp_dict() for schema in self.fixture.tools]

    async def call_tool(
        self,
        name: str,
        arguments: Mapping[str, Any] | None = None,
    ) -> JsonValue:
        del arguments
        responses = self.fixture.responses.get(name)
        if responses is None:
            raise MCPToolError(name, "tool is not present in the fixture")
        index = self._cursor.get(name, 0)
        if index >= len(responses):
            raise MCPToolError(
                name,
                f"no remaining fixture response after {index} call(s)",
            )
        self._cursor[name] = index + 1
        response = responses[index]
        if response.timeout:
            raise MCPToolTimeout(name)
        if response.error is not None:
            raise MCPToolError(
                name,
                response.error,
                error_type=response.error_type,
            )
        return response.output


def fixture_from_trace(trace: Trace) -> MCPFixture:
    """Build a fixture skeleton from schemas captured in a trace."""
    return MCPFixture(tools=read_mcp_tool_schemas(trace))


def fixture_digest(fixture: MCPFixture) -> str:
    """Stable digest of a fixture, useful for receipts and comparisons."""
    return hash_json(fixture.model_dump(mode="json"))


def canonical_schema_bytes(schema: MCPToolSchema) -> bytes:
    """Canonical JSON bytes for a single schema, exposed for debugging."""
    return canonical_json_bytes(schema.model_dump(mode="json", exclude_none=True))
