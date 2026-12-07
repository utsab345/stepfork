"""Deterministic mutation generation and pure trace transformations."""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Sequence
from itertools import pairwise
from typing import cast

from stepfork.mutation.models import Mutation, MutationError, MutationKind
from stepfork.trace import (
    Event,
    EventType,
    EvidenceManifest,
    JsonValue,
    RetrievalEvidenceRecord,
    RunEnd,
    ToolCall,
    ToolResult,
    Trace,
    TraceTotals,
)

ALL_KINDS: tuple[MutationKind, ...] = (
    MutationKind.CHANGED_OUTPUT,
    MutationKind.TOOL_ARGUMENTS,
    MutationKind.ALTERED_TOOL_RESPONSE,
    MutationKind.MISSING_TOOL_CALL,
    MutationKind.REORDERED_CALLS,
    MutationKind.MISSING_RETRIEVAL_EVIDENCE,
)

LeafPath = tuple[str | int, ...]


def generate_mutations(
    trace: Trace,
    *,
    evidence: EvidenceManifest | None = None,
    kinds: Iterable[MutationKind] | None = None,
    limit: int | None = None,
) -> list[Mutation]:
    """Generate deterministic mutations in a fixed kind and event order."""
    selected = set(kinds) if kinds is not None else set(ALL_KINDS)
    unknown = selected - set(ALL_KINDS)
    if unknown:
        raise MutationError(f"unsupported mutation kind(s): {sorted(unknown)!r}")
    if limit is not None and limit < 1:
        raise MutationError("mutation limit must be positive")
    mutations: list[Mutation] = []
    for mutation in iter_mutations(trace, evidence=evidence, kinds=selected):
        mutations.append(mutation)
        if limit is not None and len(mutations) >= limit:
            break
    return mutations


def iter_mutations(
    trace: Trace,
    *,
    evidence: EvidenceManifest | None = None,
    kinds: Iterable[MutationKind] | None = None,
) -> Iterator[Mutation]:
    """Yield mutations lazily, so large traces can be capped by the caller."""
    selected = set(kinds) if kinds is not None else set(ALL_KINDS)
    for kind in ALL_KINDS:
        if kind not in selected:
            continue
        if kind is MutationKind.CHANGED_OUTPUT:
            yield from _output_mutations(trace)
        elif kind is MutationKind.TOOL_ARGUMENTS:
            yield from _argument_mutations(trace)
        elif kind is MutationKind.ALTERED_TOOL_RESPONSE:
            yield from _response_mutations(trace)
        elif kind is MutationKind.MISSING_TOOL_CALL:
            yield from _missing_call_mutations(trace)
        elif kind is MutationKind.REORDERED_CALLS:
            yield from _reorder_mutations(trace)
        elif kind is MutationKind.MISSING_RETRIEVAL_EVIDENCE:
            yield from _retrieval_mutations(evidence)


def apply_mutation(trace: Trace, mutation: Mutation) -> Trace:
    """Return a mutated copy of ``trace`` without changing the input."""
    if mutation.kind is MutationKind.MISSING_RETRIEVAL_EVIDENCE:
        return trace.model_copy(deep=True)

    events = list(trace.events)
    if mutation.kind is MutationKind.MISSING_TOOL_CALL:
        removed = {mutation.target_event_id, *mutation.related_event_ids}
        kept = [event for event in events if event.id not in removed]
        if len(kept) == len(events):
            raise MutationError(
                f"{mutation.mutation_id}: target tool call is not present"
            )
        return _rebuild(trace, kept)

    if mutation.kind is MutationKind.REORDERED_CALLS:
        return _apply_reorder(trace, mutation)

    updates: dict[str, Event] = {}
    for event in events:
        if event.id != mutation.target_event_id:
            continue
        if mutation.kind is MutationKind.CHANGED_OUTPUT:
            if not isinstance(event, RunEnd):
                raise MutationError(
                    f"{mutation.mutation_id}: changed_output target is not RunEnd"
                )
            updates[event.id] = event.model_copy(
                update={
                    "output": _replace_at(
                        event.output, mutation.path, mutation.replacement
                    )
                }
            )
        elif mutation.kind is MutationKind.TOOL_ARGUMENTS:
            if not isinstance(event, ToolCall):
                raise MutationError(
                    f"{mutation.mutation_id}: tool_arguments target is not ToolCall"
                )
            updates[event.id] = event.model_copy(
                update={
                    "input": _replace_at(
                        event.input, mutation.path, mutation.replacement
                    )
                }
            )
        elif mutation.kind is MutationKind.ALTERED_TOOL_RESPONSE:
            if not isinstance(event, ToolResult):
                raise MutationError(
                    f"{mutation.mutation_id}: altered_tool_response target is "
                    "not ToolResult"
                )
            updates[event.id] = event.model_copy(
                update={
                    "output": _replace_at(
                        event.output, mutation.path, mutation.replacement
                    )
                }
            )
        break
    if not updates:
        raise MutationError(f"{mutation.mutation_id}: target event is not present")
    return _rebuild(trace, [updates.get(event.id, event) for event in events])


def apply_evidence_mutation(
    evidence: EvidenceManifest | None,
    mutation: Mutation,
) -> EvidenceManifest | None:
    """Apply an evidence-sidecar mutation; non-evidence mutations are no-ops."""
    if mutation.kind is not MutationKind.MISSING_RETRIEVAL_EVIDENCE:
        return evidence
    if evidence is None:
        return None
    kept = [
        record
        for record in evidence.records
        if not isinstance(record, RetrievalEvidenceRecord)
    ]
    return evidence.model_copy(update={"records": kept})


def render_path(path: LeafPath) -> str:
    """Render a JSON leaf path for a mutation description."""
    rendered = ""
    for step in path:
        if isinstance(step, int):
            rendered += f"[{step}]"
        else:
            rendered += f".{step}" if rendered else step
    return rendered or "$"


def _output_mutations(trace: Trace) -> Iterator[Mutation]:
    run_end = next(
        (event for event in reversed(trace.events) if isinstance(event, RunEnd)),
        None,
    )
    if run_end is None:
        return
    for path, value in _leaves(run_end.output, ()):
        for label, replacement in _perturb(value):
            yield Mutation(
                mutation_id=f"{MutationKind.CHANGED_OUTPUT.value}:{run_end.step}:{label}:{render_path(path)}",
                kind=MutationKind.CHANGED_OUTPUT,
                description=(
                    f"final output {render_path(path)} {label} -> "
                    f"{_preview(replacement)}"
                ),
                target_event_id=run_end.id,
                path=path,
                replacement=replacement,
            )


def _argument_mutations(trace: Trace) -> Iterator[Mutation]:
    for call in _tool_calls(trace):
        for path, value in _leaves(call.input, ()):
            for label, replacement in _perturb(value):
                yield Mutation(
                    mutation_id=(
                        f"{MutationKind.TOOL_ARGUMENTS.value}:{call.step}:{label}:"
                        f"{render_path(path)}"
                    ),
                    kind=MutationKind.TOOL_ARGUMENTS,
                    description=(
                        f"call {call.name!r} at step {call.step} argument "
                        f"{render_path(path)} {label} -> {_preview(replacement)}"
                    ),
                    target_event_id=call.id,
                    path=path,
                    replacement=replacement,
                )


def _response_mutations(trace: Trace) -> Iterator[Mutation]:
    for result in _tool_results(trace):
        for path, value in _leaves(result.output, ()):
            for label, replacement in _perturb(value):
                yield Mutation(
                    mutation_id=(
                        f"{MutationKind.ALTERED_TOOL_RESPONSE.value}:{result.step}:"
                        f"{label}:{render_path(path)}"
                    ),
                    kind=MutationKind.ALTERED_TOOL_RESPONSE,
                    description=(
                        f"response for {result.name!r} at step {result.step} "
                        f"{render_path(path)} {label} -> {_preview(replacement)}"
                    ),
                    target_event_id=result.id,
                    path=path,
                    replacement=replacement,
                )


def _missing_call_mutations(trace: Trace) -> Iterator[Mutation]:
    for call in _tool_calls(trace):
        result = _result_for(trace, call)
        related = (result.id,) if result is not None else ()
        yield Mutation(
            mutation_id=f"{MutationKind.MISSING_TOOL_CALL.value}:{call.step}",
            kind=MutationKind.MISSING_TOOL_CALL,
            description=f"remove call {call.name!r} at step {call.step}",
            target_event_id=call.id,
            related_event_ids=related,
        )


def _reorder_mutations(trace: Trace) -> Iterator[Mutation]:
    calls = _tool_calls(trace)
    for first, second in pairwise(calls):
        if first.name == second.name and first.input == second.input:
            continue
        first_result = _result_for(trace, first)
        second_result = _result_for(trace, second)
        related = tuple(
            result.id for result in (first_result, second_result) if result is not None
        )
        yield Mutation(
            mutation_id=(
                f"{MutationKind.REORDERED_CALLS.value}:{first.step}:{second.step}"
            ),
            kind=MutationKind.REORDERED_CALLS,
            description=(
                f"swap calls {first.name!r} (step {first.step}) and "
                f"{second.name!r} (step {second.step})"
            ),
            target_event_id=first.id,
            other_event_id=second.id,
            related_event_ids=related,
        )


def _retrieval_mutations(
    evidence: EvidenceManifest | None,
) -> Iterator[Mutation]:
    if evidence is None or not any(
        isinstance(record, RetrievalEvidenceRecord) for record in evidence.records
    ):
        return
    count = sum(
        isinstance(record, RetrievalEvidenceRecord) for record in evidence.records
    )
    yield Mutation(
        mutation_id=f"{MutationKind.MISSING_RETRIEVAL_EVIDENCE.value}:{count}",
        kind=MutationKind.MISSING_RETRIEVAL_EVIDENCE,
        description=f"remove {count} retrieval evidence record(s)",
    )


def _apply_reorder(trace: Trace, mutation: Mutation) -> Trace:
    target = _event_by_id(trace, mutation.target_event_id)
    other = _event_by_id(trace, mutation.other_event_id)
    if not isinstance(target, ToolCall) or not isinstance(other, ToolCall):
        raise MutationError(
            f"{mutation.mutation_id}: reorder targets are not ToolCalls"
        )
    target_result = _result_for(trace, target)
    other_result = _result_for(trace, other)

    updates: dict[str, Event] = {
        target.id: target.model_copy(update={"name": other.name, "input": other.input}),
        other.id: other.model_copy(update={"name": target.name, "input": target.input}),
    }
    if target_result is not None and other_result is not None:
        updates[target_result.id] = target_result.model_copy(
            update={"name": other_result.name, "output": other_result.output}
        )
        updates[other_result.id] = other_result.model_copy(
            update={"name": target_result.name, "output": target_result.output}
        )
    return _rebuild(
        trace,
        [updates.get(event.id, event) for event in trace.events],
    )


def _rebuild(trace: Trace, events: Sequence[Event]) -> Trace:
    totals = TraceTotals(
        events=len(events),
        llm_calls=sum(event.type is EventType.LLM_REQUEST for event in events),
        tool_calls=sum(event.type is EventType.TOOL_CALL for event in events),
        cost_usd=trace.totals.cost_usd,
        duration_ms=trace.totals.duration_ms,
    )
    return trace.model_copy(
        update={
            "events": list(events),
            "totals": totals,
        }
    )


def _event_by_id(trace: Trace, event_id: str | None) -> Event:
    if event_id is not None:
        for event in trace.events:
            if event.id == event_id:
                return event
    raise MutationError(f"mutation target event {event_id!r} is not present")


def _tool_calls(trace: Trace) -> list[ToolCall]:
    return [event for event in trace.events if isinstance(event, ToolCall)]


def _tool_results(trace: Trace) -> list[ToolResult]:
    return [event for event in trace.events if isinstance(event, ToolResult)]


def _result_for(trace: Trace, call: ToolCall) -> ToolResult | None:
    seen_call = False
    for event in trace.events:
        if event.id == call.id:
            seen_call = True
            continue
        if not seen_call:
            continue
        if isinstance(event, ToolResult) and event.name == call.name:
            return event
    return None


def _is_leaf(value: JsonValue) -> bool:
    if isinstance(value, dict | list):
        return not value
    return True


def _leaves(value: JsonValue, path: LeafPath) -> Iterator[tuple[LeafPath, JsonValue]]:
    if _is_leaf(value):
        yield path, value
        return
    if isinstance(value, dict):
        for key in sorted(value):
            yield from _leaves(value[key], (*path, key))
        return
    for index, item in enumerate(cast("list[JsonValue]", value)):
        yield from _leaves(item, (*path, index))


def _perturb(value: JsonValue) -> list[tuple[str, JsonValue]]:
    if isinstance(value, bool):
        return [("flip", not value)]
    if isinstance(value, int):
        return [("increment", value + 1), ("decrement", value - 1)]
    if isinstance(value, float):
        return [("increment", value + 1.0)]
    if isinstance(value, str):
        return [("suffix", f"{value}-mutated" if value else "mutated")]
    if value is None:
        return [("replace", "mutated")]
    if isinstance(value, list):
        return [("append", [*value, "mutated"])]
    if isinstance(value, dict):
        return [("add_key", {**value, "mutated": True})]
    return []


def _replace_at(
    value: JsonValue,
    path: LeafPath,
    replacement: JsonValue,
) -> JsonValue:
    if not path:
        return replacement
    step, *rest = path
    tail: LeafPath = tuple(rest)
    if isinstance(step, int):
        items = cast("list[JsonValue]", value)
        return [
            _replace_at(item, tail, replacement) if index == step else item
            for index, item in enumerate(items)
        ]
    mapping = cast("dict[str, JsonValue]", value)
    return {
        key: _replace_at(item, tail, replacement) if key == step else item
        for key, item in mapping.items()
    }


def _preview(value: JsonValue) -> str:
    if isinstance(value, str):
        text = value
    elif value is None or isinstance(value, bool | int | float):
        text = repr(value)
    elif isinstance(value, list):
        text = f"list[{len(value)}]"
    else:
        text = f"object[{len(cast('dict[str, JsonValue]', value))}]"
    return text if len(text) <= 40 else f"{text[:39]}…"
