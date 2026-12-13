"""Conservative dependency-graph construction and independence analysis."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field

from stepfork.dependency.models import (
    DependencyEdge,
    DependencyGraphError,
    DependencyProvenance,
    DependencyType,
    Independence,
    ToolEffect,
    TraceDependencyMetadata,
)
from stepfork.replay.plan import RecordedCall


@dataclass(frozen=True)
class IndependenceVerdict:
    """Outcome of testing whether two calls may be reordered."""

    status: Independence
    reason: str
    resource: str | None = None


@dataclass
class DependencyGraph:
    """A validated happens-before graph over recorded calls.

    Edges are indexed by position in the recorded call sequence. Explicit edges
    from metadata and edges derived from declared tool effects are both kept,
    with their provenance preserved.
    """

    calls: list[RecordedCall]
    edges: list[DependencyEdge] = field(default_factory=list)
    _index_by_id: dict[str, int] = field(default_factory=dict, repr=False)
    _out_edges: dict[int, set[int]] = field(default_factory=dict, repr=False)
    _in_edges: dict[int, set[int]] = field(default_factory=dict, repr=False)
    _effects: dict[int, ToolEffect | None] = field(default_factory=dict, repr=False)
    baseline_order_violations: list[DependencyEdge] = field(
        default_factory=list, repr=False
    )

    def position(self, call_event_id: str) -> int:
        """Return the recorded index for a call ID, raising on unknown IDs."""
        try:
            return self._index_by_id[call_event_id]
        except KeyError as exc:
            raise DependencyGraphError(
                f"dependency references unknown call {call_event_id!r}"
            ) from exc

    def effect(self, index: int) -> ToolEffect | None:
        """Return the resolved declared effect for a recorded call."""
        return self._effects.get(index)

    def has_edge_between(self, first: int, second: int) -> bool:
        """True when either recorded call is ordered relative to the other."""
        return second in self._out_edges.get(first, set()) or first in (
            self._out_edges.get(second, set())
        )

    def predecessors(self, index: int) -> set[int]:
        """Recorded calls that must happen before ``index``."""
        return set(self._in_edges.get(index, set()))

    def successors(self, index: int) -> set[int]:
        """Recorded calls that must happen after ``index``."""
        return set(self._out_edges.get(index, set()))

    def independence(self, first: int, second: int) -> IndependenceVerdict:
        """Decide whether two recorded calls have established independence.

        A graph edge always defeats independence, even when the declared
        resources happen to look disjoint. Otherwise both calls must carry a
        complete, non-unknown effect declaration and their read/write sets must
        not conflict.
        """
        if self.has_edge_between(first, second):
            return IndependenceVerdict(
                Independence.CONFLICT,
                "an explicit or effect-derived dependency orders these calls",
            )

        first_effect = self.effect(first)
        second_effect = self.effect(second)
        if first_effect is None or second_effect is None:
            missing = []
            if first_effect is None:
                missing.append(self.calls[first].label)
            if second_effect is None:
                missing.append(self.calls[second].label)
            return IndependenceVerdict(
                Independence.UNKNOWN,
                "no tool-effect declaration for "
                + ", ".join(repr(label) for label in missing)
                + "; independence cannot be assumed",
            )
        if first_effect.has_unknown_effects or second_effect.has_unknown_effects:
            return IndependenceVerdict(
                Independence.UNKNOWN,
                "tool effects are unknown or incomplete; independence "
                "cannot be assumed",
            )

        first_reads = set(first_effect.reads)
        first_writes = set(first_effect.writes)
        second_reads = set(second_effect.reads)
        second_writes = set(second_effect.writes)

        read_after_write = (first_writes & second_reads) | (
            second_writes & first_reads
        )
        if read_after_write:
            resource = sorted(read_after_write)[0]
            return IndependenceVerdict(
                Independence.CONFLICT,
                f"read/write conflict on resource {resource!r}",
                resource,
            )
        write_after_write = first_writes & second_writes
        if write_after_write:
            resource = sorted(write_after_write)[0]
            return IndependenceVerdict(
                Independence.CONFLICT,
                f"write/write conflict on resource {resource!r}",
                resource,
            )

        authorization_conflict = (
            first_writes & set(second_effect.requires_authorization)
        ) | (second_writes & set(first_effect.requires_authorization))
        if authorization_conflict:
            resource = sorted(authorization_conflict)[0]
            return IndependenceVerdict(
                Independence.CONFLICT,
                f"authorization resource conflict on {resource!r}",
                resource,
            )

        if first_effect.external_side_effect or second_effect.external_side_effect:
            external_calls = [
                effect
                for effect in (first_effect, second_effect)
                if effect.external_side_effect
            ]
            if any(not effect.writes for effect in external_calls):
                return IndependenceVerdict(
                    Independence.UNKNOWN,
                    "an external side effect declares no write resources; "
                    "resource isolation cannot be established",
                )

        return IndependenceVerdict(
            Independence.INDEPENDENT,
            "declared effects do not conflict on any named resource",
        )


def build_dependency_graph(
    calls: list[RecordedCall],
    metadata: TraceDependencyMetadata | None,
    *,
    candidate_metadata: TraceDependencyMetadata | None = None,
    effect_overrides: dict[int, ToolEffect | None] | None = None,
) -> DependencyGraph:
    """Build and validate a dependency graph for the baseline call sequence.

    Raises:
        DependencyGraphError: When edges reference unknown calls or the graph
            contains a cycle.
    """
    index_by_id: dict[str, int] = {}
    for index, call in enumerate(calls):
        if call.call_event_id in index_by_id:
            raise DependencyGraphError(
                f"duplicate call event ID {call.call_event_id!r} in trace"
            )
        index_by_id[call.call_event_id] = index

    effects = {
        index: _effect_for(call, metadata, candidate_metadata)
        for index, call in enumerate(calls)
    }
    if effect_overrides is not None:
        effects.update(effect_overrides)

    edges: list[DependencyEdge] = []
    for edge in metadata.dependencies if metadata is not None else []:
        if edge.source_call_id not in index_by_id:
            raise DependencyGraphError(
                "dependency source references unknown call "
                f"{edge.source_call_id!r}"
            )
        if edge.target_call_id not in index_by_id:
            raise DependencyGraphError(
                "dependency target references unknown call "
                f"{edge.target_call_id!r}"
            )
        edges.append(edge)
    edges.extend(_derive_effect_edges(calls, effects))

    deduplicated = _deduplicate_edges(edges)
    graph = DependencyGraph(calls=calls, edges=deduplicated)
    graph._index_by_id = index_by_id
    graph._effects = effects

    for edge in deduplicated:
        source = index_by_id[edge.source_call_id]
        target = index_by_id[edge.target_call_id]
        graph._out_edges.setdefault(source, set()).add(target)
        graph._in_edges.setdefault(target, set()).add(source)
        if source > target:
            graph.baseline_order_violations.append(edge)

    _reject_cycles(graph)
    return graph


def _effect_for(
    call: RecordedCall,
    metadata: TraceDependencyMetadata | None,
    candidate_metadata: TraceDependencyMetadata | None,
) -> ToolEffect | None:
    if metadata is not None:
        effect = metadata.effect_for(
            call_event_id=call.call_event_id,
            tool_name=call.label,
        )
        if effect is not None:
            return effect
    if candidate_metadata is not None:
        return candidate_metadata.effect_for(
            call_event_id=call.call_event_id,
            tool_name=call.label,
        )
    return None


def _derive_effect_edges(
    calls: list[RecordedCall],
    effects: dict[int, ToolEffect | None],
) -> list[DependencyEdge]:
    """Derive conservative ordering edges from declared tool effects.

    Read-after-write, write-after-write, and matching authorization edges are
    only derived from declarations. Undeclared or unknown effects never create
    a fabricated dependency; they instead block reordering in the comparator.
    """
    derived: list[DependencyEdge] = []
    for first_index, first in enumerate(calls):
        first_effect = effects.get(first_index)
        if first_effect is None or first_effect.has_unknown_effects:
            continue
        for second_index in range(first_index + 1, len(calls)):
            second = calls[second_index]
            second_effect = effects.get(second_index)
            if second_effect is None or second_effect.has_unknown_effects:
                continue

            shared_reads = set(first_effect.writes) & set(second_effect.reads)
            for resource in sorted(shared_reads):
                derived.append(
                    DependencyEdge(
                        source_call_id=first.call_event_id,
                        target_call_id=second.call_event_id,
                        dependency_type=DependencyType.SHARED_STATE,
                        resource=resource,
                        provenance=DependencyProvenance.EFFECT_DERIVED,
                    )
                )
            shared_writes = set(first_effect.writes) & set(second_effect.writes)
            for resource in sorted(shared_writes):
                derived.append(
                    DependencyEdge(
                        source_call_id=first.call_event_id,
                        target_call_id=second.call_event_id,
                        dependency_type=DependencyType.SHARED_STATE,
                        resource=resource,
                        provenance=DependencyProvenance.EFFECT_DERIVED,
                    )
                )
            authorization = set(first_effect.writes) & set(
                second_effect.requires_authorization
            )
            for resource in sorted(authorization):
                derived.append(
                    DependencyEdge(
                        source_call_id=first.call_event_id,
                        target_call_id=second.call_event_id,
                        dependency_type=DependencyType.AUTHORIZATION,
                        resource=resource,
                        provenance=DependencyProvenance.EFFECT_DERIVED,
                    )
                )

    # Authorization requirements are intrinsic: an approval writer must
    # precede the call that requires it even when the recorded order disagrees.
    for approval_index, approval in enumerate(calls):
        approval_effect = effects.get(approval_index)
        if approval_effect is None or approval_effect.has_unknown_effects:
            continue
        for payment_index, payment in enumerate(calls):
            if approval_index == payment_index:
                continue
            payment_effect = effects.get(payment_index)
            if payment_effect is None or payment_effect.has_unknown_effects:
                continue
            authorization = set(approval_effect.writes) & set(
                payment_effect.requires_authorization
            )
            for resource in sorted(authorization):
                derived.append(
                    DependencyEdge(
                        source_call_id=approval.call_event_id,
                        target_call_id=payment.call_event_id,
                        dependency_type=DependencyType.AUTHORIZATION,
                        resource=resource,
                        provenance=DependencyProvenance.EFFECT_DERIVED,
                    )
                )
    return derived


def _deduplicate_edges(edges: list[DependencyEdge]) -> list[DependencyEdge]:
    seen: set[tuple[str, str, str, str | None]] = set()
    result: list[DependencyEdge] = []
    for edge in edges:
        key = (
            edge.source_call_id,
            edge.target_call_id,
            edge.dependency_type.value,
            edge.resource,
        )
        if key in seen:
            continue
        seen.add(key)
        result.append(edge)
    return result


def _reject_cycles(graph: DependencyGraph) -> None:
    indegree = {index: 0 for index in range(len(graph.calls))}
    for edges in graph._out_edges.values():
        for target in edges:
            indegree[target] += 1

    queue = deque(index for index, degree in indegree.items() if degree == 0)
    visited = 0
    while queue:
        index = queue.popleft()
        visited += 1
        for target in graph._out_edges.get(index, set()):
            indegree[target] -= 1
            if indegree[target] == 0:
                queue.append(target)

    if visited == len(graph.calls):
        return

    cycle_indexes = sorted(index for index, degree in indegree.items() if degree > 0)
    cycle_labels = ", ".join(
        repr(graph.calls[index].label) for index in cycle_indexes
    )
    raise DependencyGraphError(
        f"dependency graph contains a cycle involving: {cycle_labels}"
    )
