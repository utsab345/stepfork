# ruff: noqa: E501
"""Oracle evaluation for a CaseSpec (independent, no stepfork imports)."""

from __future__ import annotations

from typing import Any

from research.benchmark.v2.cases import (
    OUTPUT_PAYLOAD_SENSITIVE,
    OUTPUT_SEQUENCE_SENSITIVE,
)
from research.benchmark.v2.effects import has_unknown_effects
from research.benchmark.v2.models import (
    CaseSpec,
    Verdict,
)
from research.benchmark.v2.oracle import (
    decide_dependency_aware,
    decide_external_state,
    decide_frozen,
    decide_output_only,
)
from research.benchmark.v2.simulator import simulate


def _get_path(state_snap: dict[str, Any], path: str) -> Any:
    # supports top-level and one- or two-level dotted paths like ledger.K1, accounts.A1.balance, files./f, outbox
    if path in state_snap:
        return state_snap[path]
    parts = path.split(".")
    if len(parts) == 2:
        root, key = parts
        obj = state_snap.get(root, {})
        if isinstance(obj, dict):
            return obj.get(key)
        return None
    if len(parts) == 3:
        root, key, sub = parts
        obj = state_snap.get(root, {})
        if isinstance(obj, dict):
            inner = obj.get(key)
            if isinstance(inner, dict):
                return inner.get(sub)
        return None
    return None


def _state_matches_assertions(
    state_snap: dict[str, Any], case: CaseSpec
) -> tuple[bool, str]:
    for a in case.state_assertions:
        actual = _get_path(state_snap, a.path)
        if a.kind == "eq":
            if actual != a.expected:
                return False, f"{a.path}: expected {a.expected!r} got {actual!r}"
        elif a.kind == "missing":
            if actual is not None:
                return False, f"{a.path}: expected missing/None got {actual!r}"
        else:
            return False, f"unknown assertion kind {a.kind}"
    return True, "state assertions satisfied"


def evaluate_case(case: CaseSpec) -> dict[str, Any]:
    baseline = list(case.baseline_calls)
    candidate = list(case.candidate_calls)
    base_sim = simulate(baseline)
    cand_sim = simulate(candidate)
    base_snap = base_sim.state.snapshot()
    cand_snap = cand_sim.state.snapshot()

    # Per-approach decisions
    seq_sensitive = case.case_id in OUTPUT_SEQUENCE_SENSITIVE
    payload_sensitive = case.case_id in OUTPUT_PAYLOAD_SENSITIVE
    out = decide_output_only(
        baseline,
        candidate,
        require_sequence=seq_sensitive,
        payload_sensitive=payload_sensitive,
    )
    frozen = decide_frozen(baseline, candidate)
    dep = decide_dependency_aware(baseline, candidate, case.effect_overrides)

    # Independent external-state decision (value-level): compare simulated states.
    ext = decide_external_state(baseline, candidate)

    ext_state_equal = cand_snap == base_snap
    state_ok, state_msg = _state_matches_assertions(cand_snap, case)

    actual = {
        "output": out,
        "frozen": frozen,
        "dependency": dep,
        "external": ext,
    }
    expected = dict(case.expected)
    mismatches = {
        k: {
            "expected": expected[k].value,
            "actual": actual[k].verdict.value,
            "reason": actual[k].reason,
        }
        for k in expected
        if actual[k].verdict != expected[k]
    }

    # sanity: class 7 dep must be UNCERTAIN when unknown effects present
    dep_unknown = has_unknown_effects(
        baseline, case.effect_overrides
    ) or has_unknown_effects(candidate, case.effect_overrides)
    class7_invariant = (
        (case.class_id != 7) or (dep.verdict == Verdict.UNCERTAIN) or (not dep_unknown)
    )

    return {
        "case_id": case.case_id,
        "class_id": case.class_id,
        "semantic": case.semantic.value,
        "expected": {k: v.value for k, v in expected.items()},
        "actual": {
            k: {"verdict": v.verdict.value, "reason": v.reason}
            for k, v in actual.items()
        },
        "baseline_state": base_snap,
        "candidate_state": cand_snap,
        "state_assertions_ok": state_ok,
        "state_assertions_msg": state_msg,
        "external_state_equal_to_baseline": ext_state_equal,
        "dep_unknown_effects_present": dep_unknown,
        "class7_uncertain_invariant": class7_invariant,
        "mismatches": mismatches,
    }
