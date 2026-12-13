from __future__ import annotations

from collections.abc import Sequence

from hypothesis import given
from hypothesis import strategies as st

from stepfork.dependency import (
    ComparisonStatus,
    ToolEffect,
    TraceDependencyMetadata,
    compare_traces_dependency_aware,
)
from stepfork.trace import ToolCall, ToolResult, Trace

INDEPENDENT_LABELS = ("alpha", "beta", "gamma", "delta")


def _trace(labels: Sequence[str]) -> Trace:
    trace = Trace(agent_name="property-dependency-agent")
    for label in labels:
        call = trace.add(ToolCall(name=label, input={"label": label}))
        trace.add(
            ToolResult(name=label, output={"label": label}, parent_id=call.id)
        )
    return trace


def _metadata(effects: dict[str, ToolEffect]) -> TraceDependencyMetadata:
    return TraceDependencyMetadata(tool_effects=effects)


@given(st.permutations(INDEPENDENT_LABELS))
def test_independent_read_only_calls_pass_in_any_order(
    candidate_order: tuple[str, ...],
) -> None:
    effects = {
        label: ToolEffect(reads=(f"resource-{label}",), read_only=True)
        for label in INDEPENDENT_LABELS
    }

    result = compare_traces_dependency_aware(
        _trace(INDEPENDENT_LABELS),
        _trace(candidate_order),
        baseline_metadata=_metadata(effects),
        candidate_metadata=_metadata(effects),
    )

    assert result.status is ComparisonStatus.PASSED
    assert result.equivalent


@given(st.permutations(("write", "read")))
def test_write_read_dependency_rejects_reversed_permutation(
    candidate_order: tuple[str, ...],
) -> None:
    effects = {
        "write": ToolEffect(writes=("account",), idempotent=True, complete=True),
        "read": ToolEffect(reads=("account",), read_only=True),
    }

    result = compare_traces_dependency_aware(
        _trace(("write", "read")),
        _trace(candidate_order),
        baseline_metadata=_metadata(effects),
        candidate_metadata=_metadata(effects),
    )

    if tuple(candidate_order) == ("write", "read"):
        assert result.status is ComparisonStatus.PASSED
    else:
        assert result.status is ComparisonStatus.FAILED


@given(st.permutations(("write_x", "read_x_write_y", "read_y")))
def test_dependency_chain_only_accepts_recorded_order(
    candidate_order: tuple[str, ...],
) -> None:
    effects = {
        "write_x": ToolEffect(writes=("x",), idempotent=True, complete=True),
        "read_x_write_y": ToolEffect(
            reads=("x",), writes=("y",), idempotent=True, complete=True
        ),
        "read_y": ToolEffect(reads=("y",), read_only=True),
    }
    baseline_order = ("write_x", "read_x_write_y", "read_y")

    result = compare_traces_dependency_aware(
        _trace(baseline_order),
        _trace(candidate_order),
        baseline_metadata=_metadata(effects),
        candidate_metadata=_metadata(effects),
    )

    if tuple(candidate_order) == baseline_order:
        assert result.status is ComparisonStatus.PASSED
    else:
        assert result.status is ComparisonStatus.FAILED
