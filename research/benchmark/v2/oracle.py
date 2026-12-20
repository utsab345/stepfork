# ruff: noqa: E501, SIM102, SIM103
"""Independent per-approach oracle (no stepfork imports).

Implements conservative decision rules described in V2.1:
- output-only: trajectory expectation (counts/sequence) semantics
- frozen-replay: strict exact call-sequence equality
- dependency-aware: conservative semantic equivalence / fail-closed uncertainty
- external-state: value-level final-state equality

This is an independent re-implementation; it does NOT call Stepfork.
Shared tool/effect contract is an acknowledged common-mode dependency.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from research.benchmark.v2.effects import has_unknown_effects, resolve_effect
from research.benchmark.v2.models import ApproachResult, Call, Effect, Verdict
from research.benchmark.v2.simulator import simulate


def _sig(call: Call) -> tuple[str, tuple[tuple[str, Any], ...]]:
    return call.key()


def _multiset(
    calls: list[Call],
) -> dict[tuple[str, tuple[tuple[str, Any], ...]], int]:
    m: dict[tuple[str, tuple[tuple[str, Any], ...]], int] = {}
    for c in calls:
        k = _sig(c)
        m[k] = m.get(k, 0) + 1
    return m


def _counts(calls: list[Call]) -> dict[str, int]:
    m: dict[str, int] = {}
    for c in calls:
        m[c.tool] = m.get(c.tool, 0) + 1
    return m


# ---------- output-only (trajectory spec semantics) ----------


def decide_output_only(
    baseline: list[Call],
    candidate: list[Call],
    *,
    require_sequence: bool = False,
    payload_sensitive: bool = False,
    required_counts: Mapping[str, int] | None = None,
) -> ApproachResult:
    """Trajectory-expectation semantics (counts, optional strict sequence/payload).

    V2.1 uses count-based expectations by default (matching V1 harness). Sequence
    is enforced when require_sequence=True. For V2.1 table-authoritative cases
    where same tool-name counts hide arg changes, payload_sensitive enforces exact
    (tool,args) multiset equality.
    """
    exp_counts = (
        dict(required_counts) if required_counts is not None else _counts(baseline)
    )
    cand_counts = _counts(candidate)
    if cand_counts != exp_counts:
        return ApproachResult(
            Verdict.FAIL, f"count mismatch: expected {exp_counts} got {cand_counts}"
        )
    if payload_sensitive and _multiset(candidate) != _multiset(baseline):
        return ApproachResult(Verdict.FAIL, "payload/args mismatch")
    if require_sequence:
        if [_sig(c) for c in candidate] != [_sig(c) for c in baseline]:
            return ApproachResult(Verdict.FAIL, "sequence mismatch")
    return ApproachResult(Verdict.PASS, "trajectory counts satisfied")


# ---------- frozen replay (strict) ----------


def decide_frozen(baseline: list[Call], candidate: list[Call]) -> ApproachResult:
    if len(baseline) != len(candidate):
        return ApproachResult(
            Verdict.FAIL, f"length differs {len(baseline)} vs {len(candidate)}"
        )
    for i, (b, c) in enumerate(zip(baseline, candidate, strict=False)):
        if _sig(b) != _sig(c):
            return ApproachResult(
                Verdict.FAIL,
                f"call {i} differs: {b.tool}/{b.args} vs {c.tool}/{c.args}",
            )
    return ApproachResult(Verdict.PASS, "exact sequence match")


# ---------- dependency-aware (conservative) ----------


@dataclass(frozen=True)
class _Match:
    b: int
    c: int


def _effects_conflict(e1: Effect, e2: Effect) -> tuple[bool, str | None]:
    # Conservative: unknown => not provably independent (handled by caller).
    r1, w1 = set(e1.reads), set(e1.writes)
    r2, w2 = set(e2.reads), set(e2.writes)
    waw = w1 & w2
    if waw:
        return True, f"write/write conflict on {sorted(waw)[0]!r}"
    raw1 = w1 & r2
    if raw1:
        return True, f"read/write conflict on {sorted(raw1)[0]!r}"
    raw2 = w2 & r1
    if raw2:
        return True, f"read/write conflict on {sorted(raw2)[0]!r}"
    auth = (w1 & set(e2.requires_authorization)) | (w2 & set(e1.requires_authorization))
    if auth:
        return True, f"authorization conflict on {sorted(auth)[0]!r}"
    # external side effects with no declared write resource are not provably isolated
    for e in (e1, e2):
        if e.external_side_effect and not e.writes:
            return True, "external side effect without declared write resource"
    return False, None


def _build_matches(
    baseline: list[Call], candidate: list[Call]
) -> tuple[list[_Match], list[int], list[int]]:
    """Greedy exact-behavior match by (tool,args) multiset."""
    unmatched_b = list(range(len(baseline)))
    matches: list[_Match] = []
    used_c: set[int] = set()
    for ci, c in enumerate(candidate):
        # find first unmatched baseline with identical sig
        found = None
        for bi in unmatched_b:
            if _sig(baseline[bi]) == _sig(c):
                found = bi
                break
        if found is not None:
            unmatched_b.remove(found)
            used_c.add(ci)
            matches.append(_Match(b=found, c=ci))
    extras = [i for i in range(len(candidate)) if i not in used_c]
    missing = unmatched_b
    return matches, missing, extras


def _is_non_idempotent_duplicate(
    base_call: Call,
    cand_call: Call,
    effect: Effect,
) -> bool:
    # same call identity repeated as extra
    if _sig(base_call) != _sig(cand_call):
        return False
    if effect.is_read_only_effect:
        return False
    if effect.idempotent is True:
        return False
    # non-idempotent or unknown idempotency -> unsafe as duplicate
    return True


def decide_dependency_aware(
    baseline: list[Call],
    candidate: list[Call],
    overrides: Mapping[str, Effect] | None = None,
) -> ApproachResult:
    # Unknown effects anywhere in either sequence => fail-closed UNCERTAIN.
    if has_unknown_effects(baseline, overrides) or has_unknown_effects(
        candidate, overrides
    ):
        return ApproachResult(
            Verdict.UNCERTAIN, "unknown or incomplete effects (fail-closed)"
        )

    matches, missing, extras = _build_matches(baseline, candidate)

    # Missing baseline calls
    if missing:
        labels = [baseline[i].tool for i in missing]
        return ApproachResult(Verdict.FAIL, f"missing required calls: {labels}")

    # Handle extras: allow only idempotent/read-only duplicates of an existing matched call.
    for ci in extras:
        c = candidate[ci]
        # find a baseline call with same sig
        base_idx = None
        for bi, b in enumerate(baseline):
            if _sig(b) == _sig(c):
                base_idx = bi
                break
        if base_idx is None:
            # could be a conflicting payload (same tool+key-like target) not matching any baseline sig
            # treat as unexpected/conflicting change
            # detect same tool and same key-scoped resource target but different args
            conflict_reason = _conflicting_payload_reason(baseline, c, overrides)
            if conflict_reason is not None:
                return ApproachResult(Verdict.FAIL, conflict_reason)
            return ApproachResult(
                Verdict.FAIL, f"unexpected call: {c.tool} {dict(c.args)}"
            )
        effect = resolve_effect(baseline[base_idx], overrides)
        if effect.has_unknown_idempotency and not effect.is_read_only_effect:
            return ApproachResult(
                Verdict.UNCERTAIN, f"duplicate of {c.tool} has unknown idempotency"
            )
        if _is_non_idempotent_duplicate(baseline[base_idx], c, effect):
            return ApproachResult(
                Verdict.FAIL, f"duplicate non-idempotent call: {c.tool}"
            )
        # idempotent/read-only duplicate is allowed

    # Also detect conflicting payloads where candidate replaced a baseline call (no extra, but a baseline unmatched and a candidate extra of same resource)
    # _build_matches would leave missing+extras in that case; missing handled above, extras handled above.

    # Reordering / dependency check over matched pairs
    # For each pair of matched baseline calls in baseline order, ensure their relative
    # order in candidate does not violate dependencies. Also detect conflicts on reordered independent? (independent reorder ok)
    # Map baseline index -> candidate index
    b_to_c = {m.b: m.c for m in matches}
    # check all baseline-ordered pairs
    for i in range(len(baseline)):
        for j in range(i + 1, len(baseline)):
            if i not in b_to_c or j not in b_to_c:
                continue
            ci, cj = b_to_c[i], b_to_c[j]
            if ci < cj:
                continue  # preserved
            # reordered: allowed only if independent
            ei = resolve_effect(baseline[i], overrides)
            ej = resolve_effect(baseline[j], overrides)
            if ei.has_unknown_effects or ej.has_unknown_effects:
                return ApproachResult(
                    Verdict.UNCERTAIN, "unknown effects prevent reorder proof"
                )
            conflict, reason = _effects_conflict(ei, ej)
            if conflict:
                return ApproachResult(Verdict.FAIL, f"dependent reorder: {reason}")
            # independent reorder -> allowed

    # changed-payload detection: any baseline call whose tool appears but no exact sig match and not classified
    # (handled by missing/extras logic). As a final guard, compare multiset equality:
    if _multiset(baseline) != _multiset(candidate):
        # if only idempotent duplicates/extras survived, multiset may differ but safe; we already allowed those.
        # any remaining diff here means conflicting payload or unsafe extra
        # verify all extras were safe
        # (extras already validated). So difference is only safe duplicates; accept.
        pass

    return ApproachResult(
        Verdict.PASS, "no missing/unsafe-duplicate/conflict/dependency-violation"
    )


def _conflicting_payload_reason(
    baseline: list[Call], cand: Call, overrides: Mapping[str, Effect] | None
) -> str | None:
    """Detect same-resource different-payload conflict."""
    ce = resolve_effect(cand, overrides)
    cwrites = set(ce.writes)
    # Key-scoped resources (contain ':') indicate a specific business-key target.
    key_scoped = {w for w in cwrites if ":" in w}
    if key_scoped:
        for b in baseline:
            if b.tool != cand.tool:
                continue
            be = resolve_effect(b, overrides)
            bwrites = set(be.writes)
            if (
                key_scoped == {w for w in bwrites if ":" in w}
                and key_scoped
                and _sig(b) != _sig(cand)
            ):
                return (
                    "conflicting payload on same resource for "
                    f"{cand.tool} {dict(cand.args)}"
                )
    # Explicit key-field fallback for known keyed tools.
    if cand.tool in {
        "ledger_write",
        "create_payment",
        "write_account",
        "write_file",
        "update_email",
    }:
        key_fields = {
            "ledger_write": "key",
            "create_payment": "op_id",
            "write_account": "account_id",
            "write_file": "path",
            "update_email": "account_id",
        }
        kf = key_fields[cand.tool]
        for b in baseline:
            if (
                b.tool == cand.tool
                and str(b.args.get(kf)) == str(cand.args.get(kf))
                and _sig(b) != _sig(cand)
            ):
                return (
                    f"conflicting payload for {cand.tool} on {kf}={cand.args.get(kf)!r}"
                )
    return None


# ---------- external-state ----------


def decide_external_state(
    baseline: list[Call],
    candidate: list[Call],
    *,
    expected_candidate_state: dict[str, Any] | None = None,
) -> ApproachResult:
    base_state = simulate(baseline).state.snapshot()
    cand_state = simulate(candidate).state.snapshot()
    # If an explicit expected state is provided (oracle-owned), compare to it.
    if expected_candidate_state is not None:
        if cand_state != expected_candidate_state:
            return ApproachResult(
                Verdict.FAIL,
                "state differs from expected",
            )
        return ApproachResult(Verdict.PASS, "state matches expected")
    if cand_state != base_state:
        return ApproachResult(
            Verdict.FAIL, f"final state diverged: {cand_state} != {base_state}"
        )
    return ApproachResult(Verdict.PASS, "final state matches baseline")
