"""Semantic comparison of two recorded agent behaviors.

Timestamps, event IDs, run IDs, and wall-clock durations are ignored by
default. Comparison covers dependency call order, tool names, LLM models,
inputs, outputs, error types, state changes, and run status.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from stepfork.diff.compare import collect_field_changes, values_equal
from stepfork.diff.models import (
    ChangeKind,
    DiffResult,
    FieldChange,
    StepDiff,
    TraceSummary,
)
from stepfork.replay.plan import extract_recorded_calls
from stepfork.trace import (
    ErrorEvent,
    JsonValue,
    LLMRequest,
    RunEnd,
    StateChange,
    ToolCall,
    Trace,
)
from stepfork.trace.canonical import canonical_json_bytes
from stepfork.trace.redaction import redact_json

TraceInput = str | Path | Trace


@dataclass(frozen=True)
class BehaviorStep:
    """One comparable unit of agent behavior extracted from a trace."""

    step_type: str
    label: str
    payload: dict[str, JsonValue]


def diff_traces(
    baseline: TraceInput,
    candidate: TraceInput,
) -> DiffResult:
    """Compare baseline and candidate traces as structured behavior.

    Accepts `.sftrace` paths or already-loaded :class:`Trace` objects and
    raises `TraceStorageError` for unreadable bundles.
    """
    baseline_trace = _load(baseline)
    candidate_trace = _load(candidate)

    baseline_steps = extract_behavior(baseline_trace)
    candidate_steps = extract_behavior(candidate_trace)
    # The terminal run event describes the whole run. Align it with the other
    # terminal run event even when one side inserted an error event before it.
    if (
        baseline_steps
        and candidate_steps
        and baseline_steps[-1].step_type == "run"
        and candidate_steps[-1].step_type == "run"
    ):
        steps = _diff_steps(baseline_steps[:-1], candidate_steps[:-1])
        run_diff = _diff_steps(baseline_steps[-1:], candidate_steps[-1:])[0]
        steps.append(run_diff.model_copy(update={"index": len(steps)}))
    else:
        steps = _diff_steps(baseline_steps, candidate_steps)

    added = sum(step.kind == "added" for step in steps)
    removed = sum(step.kind == "removed" for step in steps)
    changed = sum(step.kind == "changed" for step in steps)
    reordered = sum(step.kind == "reordered" for step in steps)
    unchanged = sum(step.kind == "unchanged" for step in steps)
    first_divergence_index = next(
        (step.index for step in steps if step.kind != "unchanged"), None
    )

    return DiffResult(
        equivalent=added == 0 and removed == 0 and changed == 0 and reordered == 0,
        baseline=_summary(baseline_trace, baseline),
        candidate=_summary(candidate_trace, candidate),
        steps=steps,
        added=added,
        removed=removed,
        changed=changed,
        reordered=reordered,
        unchanged=unchanged,
        first_divergence_index=first_divergence_index,
    )


def extract_behavior(trace: Trace) -> list[BehaviorStep]:
    """Extract the ordered, sanitized behavior steps from a trace."""
    calls = {call.call_event_id: call for call in extract_recorded_calls(trace)}
    steps: list[BehaviorStep] = []

    for event in trace.events:
        if isinstance(event, ToolCall | LLMRequest):
            call = calls.get(event.id)
            if call is None:  # pragma: no cover - defensive
                continue
            steps.append(
                BehaviorStep(
                    step_type=call.kind,
                    label=call.label,
                    payload=_sanitized_payload(
                        input=call.input,
                        output=call.output,
                        status=call.status.value,
                    ),
                )
            )
        elif isinstance(event, StateChange):
            steps.append(
                BehaviorStep(
                    step_type="state",
                    label=event.key or "state",
                    payload={
                        "before": _sanitize(event.before),
                        "after": _sanitize(event.after),
                    },
                )
            )
        elif isinstance(event, ErrorEvent):
            steps.append(
                BehaviorStep(
                    step_type="error",
                    label=event.error_type,
                    payload={"message": _sanitize(event.message)},
                )
            )
        elif isinstance(event, RunEnd):
            steps.append(
                BehaviorStep(
                    step_type="run",
                    label="run",
                    payload={
                        "run_status": event.run_status.value,
                        "output": _sanitize(event.output),
                    },
                )
            )

    return steps


def _diff_steps(
    baseline_steps: list[BehaviorStep],
    candidate_steps: list[BehaviorStep],
) -> list[StepDiff]:
    alignment = _align_steps(baseline_steps, candidate_steps)
    diffs: list[StepDiff] = []
    for out_index, (kind, baseline_index, candidate_index) in enumerate(alignment):
        if kind == "added":
            assert candidate_index is not None
            step = candidate_steps[candidate_index]
            diffs.append(
                StepDiff(
                    index=out_index,
                    kind="added",
                    step_type=step.step_type,
                    label=step.label,
                    baseline_index=None,
                    candidate_index=candidate_index,
                    changes=[],
                    explanation=_explain_added(step),
                )
            )
            continue
        if kind == "removed":
            assert baseline_index is not None
            step = baseline_steps[baseline_index]
            diffs.append(
                StepDiff(
                    index=out_index,
                    kind="removed",
                    step_type=step.step_type,
                    label=step.label,
                    baseline_index=baseline_index,
                    candidate_index=None,
                    changes=[],
                    explanation=_explain_removed(step),
                )
            )
            continue

        assert baseline_index is not None and candidate_index is not None
        baseline_step = baseline_steps[baseline_index]
        candidate_step = candidate_steps[candidate_index]
        changes = _collect_step_changes(baseline_step, candidate_step)
        resolved_kind: ChangeKind
        if kind == "reordered" and changes:
            # Reordered alignment is for identical payload moves; any payload
            # delta is reported as a change for clarity.
            resolved_kind = "changed"
        elif kind == "reordered":
            resolved_kind = "reordered"
        else:
            resolved_kind = "changed" if changes else "unchanged"
        keys = sorted(set(baseline_step.payload) | set(candidate_step.payload))
        diffs.append(
            StepDiff(
                index=out_index,
                kind=resolved_kind,
                step_type=baseline_step.step_type,
                label=baseline_step.label,
                baseline_index=baseline_index,
                candidate_index=candidate_index,
                fields=keys,
                changes=changes,
                explanation=_explain_aligned(
                    kind=kind,
                    baseline_step=baseline_step,
                    candidate_step=candidate_step,
                    baseline_index=baseline_index,
                    candidate_index=candidate_index,
                    changes=changes,
                ),
            )
        )
    return diffs


def _collect_step_changes(
    baseline_step: BehaviorStep, candidate_step: BehaviorStep
) -> list[FieldChange]:
    changes: list[FieldChange] = []
    if baseline_step.step_type != candidate_step.step_type:
        changes.append(
            FieldChange(
                path="type",
                kind="changed",
                expected=baseline_step.step_type,
                actual=candidate_step.step_type,
            )
        )
    if baseline_step.label != candidate_step.label:
        changes.append(
            FieldChange(
                path="label",
                kind="changed",
                expected=baseline_step.label,
                actual=candidate_step.label,
            )
        )
    for key in sorted(set(baseline_step.payload) | set(candidate_step.payload)):
        if key not in baseline_step.payload:
            changes.append(
                FieldChange(
                    path=key,
                    kind="added",
                    expected=None,
                    actual=candidate_step.payload[key],
                )
            )
        elif key not in candidate_step.payload:
            changes.append(
                FieldChange(
                    path=key,
                    kind="removed",
                    expected=baseline_step.payload[key],
                    actual=None,
                )
            )
        else:
            collect_field_changes(
                baseline_step.payload[key],
                candidate_step.payload[key],
                path=key,
                output=changes,
            )
    return changes


def _align_steps(
    baseline_steps: list[BehaviorStep],
    candidate_steps: list[BehaviorStep],
) -> list[tuple[str, int | None, int | None]]:
    exact_pairs = _pair_exact(baseline_steps, candidate_steps)
    exact_b = {b for b, _ in exact_pairs}
    exact_c = {c for _, c in exact_pairs}

    # LCS over exact pairs in baseline order gives unchanged anchors; others moved.
    lcs = _lcs_pairs(exact_pairs)
    lcs_set = set(lcs)

    changed_pairs = _pair_changed(
        baseline_steps, candidate_steps, exact_b=exact_b, exact_c=exact_c
    )
    changed_b = {b for b, _ in changed_pairs}
    changed_c = {c for _, c in changed_pairs}

    removed = [
        i for i in range(len(baseline_steps)) if i not in exact_b and i not in changed_b
    ]
    added = [
        i
        for i in range(len(candidate_steps))
        if i not in exact_c and i not in changed_c
    ]

    events: list[tuple[int, int, int, str, int | None, int | None]] = []
    # anchor: candidate index for placed items, baseline index for removals.
    for bi in removed:
        anchor = _removal_anchor(bi, exact_pairs, changed_pairs)
        events.append((1, anchor, bi, "removed", bi, None))
    for bi, ci in changed_pairs:
        events.append((0, ci, bi, "changed", bi, ci))
    for bi, ci in exact_pairs:
        kind = "unchanged" if (bi, ci) in lcs_set else "reordered"
        events.append((0, ci, bi, kind, bi, ci))
    for ci in added:
        events.append((2, ci, 0, "added", None, ci))

    events.sort(key=lambda e: (e[1], e[0], e[2]))
    return [(kind, bi, ci) for _, _, _, kind, bi, ci in events]


def _pair_exact(
    baseline_steps: list[BehaviorStep], candidate_steps: list[BehaviorStep]
) -> list[tuple[int, int]]:
    b_by_key: dict[tuple[str, str, str], list[int]] = {}
    for i, step in enumerate(baseline_steps):
        b_by_key.setdefault(_alignment_key(step), []).append(i)
    for key in b_by_key:
        b_by_key[key].sort()

    used_b: set[int] = set()
    pairs: list[tuple[int, int]] = []
    # Prefer position-stable matches for repeated identical calls. This keeps
    # deterministic, human-predictable alignment when ambiguities exist.
    for j, step in enumerate(candidate_steps):
        key = _alignment_key(step)
        bucket = [i for i in b_by_key.get(key, []) if i not in used_b]
        if not bucket:
            continue
        same_index = j if j in bucket else None
        if same_index is not None:
            chosen = same_index
        else:
            chosen = min(bucket, key=lambda i: (abs(i - j), i))
        used_b.add(chosen)
        pairs.append((chosen, j))
    pairs.sort(key=lambda p: (p[0], p[1]))
    return pairs


def _lcs_pairs(pairs: list[tuple[int, int]]) -> list[tuple[int, int]]:
    # pairs sorted by baseline index; LCS by candidate index preserves both orders.
    if not pairs:
        return []
    n = len(pairs)
    tails: list[int] = []  # indices in pairs
    tail_vals: list[int] = []
    prev = [-1] * n
    import bisect

    for i, (_, ci) in enumerate(pairs):
        pos = bisect.bisect_left(tail_vals, ci)
        if pos > 0:
            prev[i] = tails[pos - 1]
        if pos == len(tails):
            tails.append(i)
            tail_vals.append(ci)
        else:
            tails[pos] = i
            tail_vals[pos] = ci
    k = tails[-1]
    out: list[tuple[int, int]] = []
    while k != -1:
        out.append(pairs[k])
        k = prev[k]
    out.reverse()
    return out


def _pair_changed(
    baseline_steps: list[BehaviorStep],
    candidate_steps: list[BehaviorStep],
    *,
    exact_b: set[int],
    exact_c: set[int],
) -> list[tuple[int, int]]:
    baseline_indexes = [i for i in range(len(baseline_steps)) if i not in exact_b]
    candidate_indexes = [i for i in range(len(candidate_steps)) if i not in exact_c]
    candidates: list[tuple[float, int, int, int, int]] = []
    for bi in baseline_indexes:
        for ci in candidate_indexes:
            score, _kind = _match_score(baseline_steps[bi], candidate_steps[ci])
            if score < 0.45:
                continue
            candidates.append((score, -abs(bi - ci), -ci, bi, ci))
    candidates.sort(reverse=True)
    used_b: set[int] = set()
    used_c: set[int] = set()
    pairs: list[tuple[int, int]] = []
    for _score, _neg_dist, _neg_ci, bi, ci in candidates:
        if bi in used_b or ci in used_c:
            continue
        used_b.add(bi)
        used_c.add(ci)
        pairs.append((bi, ci))
    pairs.sort(key=lambda p: (p[1], p[0]))
    return pairs


def _removal_anchor(
    bi: int,
    exact_pairs: list[tuple[int, int]],
    changed_pairs: list[tuple[int, int]],
) -> int:
    # Place removal near the next matched candidate item after this baseline
    # position; if none, after last matched candidate.
    anchors = [ci for b, ci in [*exact_pairs, *changed_pairs] if b > bi]
    if anchors:
        return min(anchors)
    anchors_all = [ci for _, ci in [*exact_pairs, *changed_pairs]]
    if anchors_all:
        return max(anchors_all) + 1
    return bi


def _match_score(
    baseline_step: BehaviorStep, candidate_step: BehaviorStep
) -> tuple[float, str]:
    if baseline_step.step_type != candidate_step.step_type:
        return (0.0, "changed")
    same_label = baseline_step.label == candidate_step.label
    same_payload = values_equal(baseline_step.payload, candidate_step.payload)
    if same_payload and same_label:
        return (1.0, "reordered")
    if same_payload:
        return (0.96, "changed")
    if same_label:
        similarity = _payload_similarity(baseline_step.payload, candidate_step.payload)
        return (0.75 + (0.2 * similarity), "changed")
    similarity = _payload_similarity(baseline_step.payload, candidate_step.payload)
    if similarity >= 0.9:
        return (0.55 + (0.2 * similarity), "changed")
    return (0.0, "changed")


def _payload_similarity(a: dict[str, JsonValue], b: dict[str, JsonValue]) -> float:
    keys = set(a) | set(b)
    if not keys:
        return 1.0
    same = 0
    for key in keys:
        if key in a and key in b and values_equal(a[key], b[key]):
            same += 1
    return same / len(keys)


def _alignment_key(step: BehaviorStep) -> tuple[str, str, str]:
    payload = canonical_json_bytes(step.payload).decode("utf-8")
    return (step.step_type, step.label, payload)


def _explain_added(step: BehaviorStep) -> str:
    return f"Added {step.step_type} '{step.label}'."


def _explain_removed(step: BehaviorStep) -> str:
    return f"Removed {step.step_type} '{step.label}'."


def _explain_aligned(
    *,
    kind: str,
    baseline_step: BehaviorStep,
    candidate_step: BehaviorStep,
    baseline_index: int,
    candidate_index: int,
    changes: list[FieldChange],
) -> str | None:
    if kind == "reordered":
        direction = "later" if candidate_index > baseline_index else "earlier"
        return (
            f"Moved {baseline_step.step_type} '{baseline_step.label}' {direction} "
            f"(baseline step {baseline_index + 1} -> "
            f"candidate step {candidate_index + 1})."
        )
    if not changes:
        return None
    paths = [change.path for change in changes]
    if paths == ["run_status"]:
        return "Run status changed."
    if paths == ["label"] and baseline_step.step_type == candidate_step.step_type:
        return (
            f"Step label changed from '{baseline_step.label}' to "
            f"'{candidate_step.label}'."
        )
    shown = ", ".join(paths[:3])
    suffix = "" if len(paths) <= 3 else f", +{len(paths) - 3} more"
    return (
        f"Changed {candidate_step.step_type} '{candidate_step.label}' "
        f"fields: {shown}{suffix}."
    )


def _sanitized_payload(
    *,
    input: JsonValue,
    output: JsonValue | None,
    status: str,
) -> dict[str, JsonValue]:
    return {
        "input": _sanitize(input),
        "output": _sanitize(output),
        "status": status,
    }


def _sanitize(value: JsonValue | None) -> JsonValue:
    return redact_json(value).value


def _summary(trace: Trace, source: TraceInput) -> TraceSummary:
    path = str(source) if isinstance(source, str | Path) else None
    return TraceSummary(
        path=path,
        agent_name=trace.agent_name,
        run_id=trace.run_id,
        status=trace.status.value,
        events=len(trace.events),
    )


def _load(source: TraceInput) -> Trace:
    if isinstance(source, Trace):
        return source
    return Trace.load(Path(source))


def steps_equivalent(left: BehaviorStep, right: BehaviorStep) -> bool:
    """Return True when two behavior steps describe identical behavior."""
    if left.step_type != right.step_type or left.label != right.label:
        return False
    if set(left.payload) != set(right.payload):
        return False
    return all(
        values_equal(left.payload[key], right.payload[key]) for key in left.payload
    )
