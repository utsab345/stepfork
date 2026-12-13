from __future__ import annotations

from pathlib import Path

import pytest

from stepfork import record, trace_tool
from stepfork.dependency import (
    DependencyEdge,
    DependencyGraphError,
    DependencyType,
    Independence,
    ToolEffect,
    TraceDependencyMetadata,
    build_dependency_graph,
)
from stepfork.replay.plan import RecordedCall, extract_recorded_calls
from stepfork.trace import Trace


@trace_tool(name="alpha")
def alpha() -> dict[str, str]:
    return {"name": "alpha"}


@trace_tool(name="beta")
def beta() -> dict[str, str]:
    return {"name": "beta"}


@trace_tool(name="write_a")
def write_a() -> dict[str, bool]:
    return {"ok": True}


@trace_tool(name="read_a")
def read_a() -> dict[str, bool]:
    return {"ok": True}


@trace_tool(name="approve")
def approve() -> dict[str, bool]:
    return {"approved": True}


@trace_tool(name="charge")
def charge() -> dict[str, bool]:
    return {"charged": True}


def _calls(tmp_path: Path, action: object) -> list[RecordedCall]:
    path = tmp_path / "trace.sftrace"
    with record("graph-agent", output=path):
        action()  # type: ignore[operator]
    return extract_recorded_calls(Trace.load(path))


def test_declared_effect_order_derives_write_read_edge(tmp_path: Path) -> None:
    calls = _calls(tmp_path, lambda: (write_a(), read_a()))
    metadata = TraceDependencyMetadata(
        tool_effects={
            "write_a": ToolEffect(writes=("account",), complete=True),
            "read_a": ToolEffect(reads=("account",), read_only=True),
        }
    )

    graph = build_dependency_graph(calls, metadata)

    assert len(graph.edges) == 1
    edge = graph.edges[0]
    assert edge.dependency_type is DependencyType.SHARED_STATE
    assert edge.resource == "account"
    assert graph.independence(0, 1).status is Independence.CONFLICT


def test_independent_read_only_effects_are_independent(tmp_path: Path) -> None:
    calls = _calls(tmp_path, lambda: (alpha(), beta()))
    metadata = TraceDependencyMetadata(
        tool_effects={
            "alpha": ToolEffect(reads=("a",), read_only=True),
            "beta": ToolEffect(reads=("b",), read_only=True),
        }
    )

    graph = build_dependency_graph(calls, metadata)

    assert not graph.edges
    assert graph.independence(0, 1).status is Independence.INDEPENDENT


def test_missing_or_unknown_effects_never_prove_independence(tmp_path: Path) -> None:
    calls = _calls(tmp_path, lambda: (alpha(), beta()))

    empty = build_dependency_graph(calls, None)
    unknown = build_dependency_graph(
        calls,
        TraceDependencyMetadata(
            tool_effects={
                "alpha": ToolEffect(unknown=True),
                "beta": ToolEffect(reads=("b",), read_only=True),
            }
        ),
    )

    assert empty.independence(0, 1).status is Independence.UNKNOWN
    assert unknown.independence(0, 1).status is Independence.UNKNOWN


def test_unknown_effect_cannot_be_reordered_across_known_write(
    tmp_path: Path,
) -> None:
    calls = _calls(tmp_path, lambda: (write_a(), read_a()))
    metadata = TraceDependencyMetadata(
        tool_effects={
            "write_a": ToolEffect(writes=("account",), complete=True),
            "read_a": ToolEffect(unknown=True),
        }
    )

    graph = build_dependency_graph(calls, metadata)

    assert graph.independence(0, 1).status is Independence.UNKNOWN
    assert not graph.edges


def test_authorization_edge_is_intrinsic_to_declared_requirement(
    tmp_path: Path,
) -> None:
    calls = _calls(tmp_path, lambda: (charge(), approve()))
    metadata = TraceDependencyMetadata(
        tool_effects={
            "approve": ToolEffect(writes=("order-1",), complete=True),
            "charge": ToolEffect(
                writes=("payment-1",),
                external_side_effect=True,
                idempotent=False,
                requires_authorization=("order-1",),
                complete=True,
            ),
        }
    )

    graph = build_dependency_graph(calls, metadata)

    assert any(
        edge.dependency_type is DependencyType.AUTHORIZATION
        for edge in graph.edges
    )
    assert graph.baseline_order_violations


def test_unknown_edge_reference_raises(tmp_path: Path) -> None:
    calls = _calls(tmp_path, lambda: alpha())
    metadata = TraceDependencyMetadata(
        dependencies=[
            DependencyEdge(
                source_call_id="missing",
                target_call_id=calls[0].call_event_id,
                dependency_type=DependencyType.EXPLICIT,
            )
        ]
    )

    with pytest.raises(DependencyGraphError, match="unknown call"):
        build_dependency_graph(calls, metadata)


def test_dependency_cycle_is_rejected(tmp_path: Path) -> None:
    calls = _calls(tmp_path, lambda: (alpha(), beta()))
    metadata = TraceDependencyMetadata(
        dependencies=[
            DependencyEdge(
                source_call_id=calls[0].call_event_id,
                target_call_id=calls[1].call_event_id,
                dependency_type=DependencyType.EXPLICIT,
            ),
            DependencyEdge(
                source_call_id=calls[1].call_event_id,
                target_call_id=calls[0].call_event_id,
                dependency_type=DependencyType.EXPLICIT,
            ),
        ]
    )

    with pytest.raises(DependencyGraphError, match="cycle"):
        build_dependency_graph(calls, metadata)


def test_duplicate_effect_edges_are_deduplicated(tmp_path: Path) -> None:
    calls = _calls(tmp_path, lambda: (write_a(), read_a()))
    metadata = TraceDependencyMetadata(
        tool_effects={
            "write_a": ToolEffect(writes=("account", "account"), complete=True),
            "read_a": ToolEffect(reads=("account",), read_only=True),
        }
    )

    graph = build_dependency_graph(calls, metadata)

    assert len(graph.edges) == 1
