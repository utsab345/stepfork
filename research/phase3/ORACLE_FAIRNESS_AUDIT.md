# Oracle Fairness Audit — Phase 2 Pilot

**Date:** 2026-12-11  
**Scope:** Five oracle conditions implemented in `research/experiments/phase2_pilot/harness.py` and their use in `run_phase2_pilot.py`.  
**Status:** Maintainer audit; not independent review.

## Summary

The five conditions are **not equivalent oracles**; they are intentionally different evaluation targets. This is acceptable only if reported as such. Current implementation has two fairness risks: (1) spec-derived "trajectory" oracle includes task-family-specific hardcoded rules not fully declared in task JSON, and (2) run-pinned oracles use reference execution artifacts while spec oracles use specs, which is intended but gives different information sources. No oracle had access to hidden ground-truth labels during evaluation; labels were used only for metric aggregation.

## Per-oracle audit

| Oracle | Kind | Information available | Information unavailable | Expected behavior | Known weaknesses | Failure modes | Fairness assessment |
|---|---|---|---|---|---|---|---|
| `exact_output_golden` | Run-pinned | Reference run output only; actual case output. | Task spec text, tool trajectory, allowed benign variants, ground-truth labels. | Pass iff actual output == reference output (deep equality). | Rejects any benign output variation; accepts buggy outputs only when identical to reference (rare). | False positives on harmless formatting/paraphrase/order differences; false negatives when bug preserves output but violates trajectory. | Fair as a run-pinned control. Unfair if interpreted as semantic correctness oracle. |
| `run_pinned_behavioral` | Run-pinned | Reference output and reference tool name+args sequence; actual output and tool name+args sequence. | Spec text, semantic equivalence rules, labels. | Pass iff output equal and tool sequence (name+args) exactly equal. | Strictest condition; rejects benign call-order changes and extra harmless reads. | High FP on benign trajectory variation; may miss bugs not visible in recorded args/output. | Fair as strict replay/run-pinned control. Not comparable as "better/worse" to spec oracles without stating target difference. |
| `spec_output` | Spec-derived | Task spec `output_contract` only; actual output. | Reference trace/output, other variants, labels, tool trajectory. | Pass iff output satisfies declared contract (exact fields, required facts/phrases, citations, forbidden phrases, no extra keys). | String-containment semantics are brittle; can miss semantic bugs that include required tokens; can false-positive on phrasing not anticipated unless spec updated (post-hoc risk). | FN when wrong answer still contains required strings; FP when benign phrasing omitted required token. | Fair given declared target, but quality depends on spec quality. Current specs were post-hoc tuned for 3 tasks (leakage risk). |
| `spec_trajectory` | Spec-derived (partly) | Task spec required tool interactions + actual tool calls; plus hardcoded harness rules for `support.refund_*` and `research.*` task families. | Reference trace, labels, full semantic state except encoded rules. | Pass iff required interactions present and family-specific behavioral constraints hold. | Not fully declarative: support/research rules are in harness code, not schema fields. New domains need code changes; reviewers cannot fully audit from JSON. | Misses bugs outside encoded rules (e.g. wrong answer with valid trajectory); may encode maintainer assumptions. | **Fairness concern:** implementation advantage/opacity. Spec-derived claim is partially overstated. |
| `combined_stepfork_behavioral_spec` | Spec-derived (partly) | Conjunction of `spec_output` and `spec_trajectory`. | Reference trace, labels. | Pass iff both spec output and spec trajectory pass. | Inherits both weaknesses; can still miss semantic bugs not covered by string/trajectory rules. | FN on uncovered semantic regressions; FP from brittle output contract. | Fair as combined spec check, but only as good as the two components and their spec/harness encoding. |

## Equivalent-observation check

- **Same case observations:** Yes. All oracles evaluated the same normalized actual case result (`output`, `tool_calls`) from the same execution.
- **Same reference artifact access:** Run-pinned oracles used reference case execution result; spec oracles did not. This is intentional (different condition). It must not be described as spec oracles "seeing less of the same thing" unfairly; they are testing a different hypothesis.
- **Ground-truth labels:** Not used by any oracle decision function. Used only after evaluation for TP/FP/TN/FN aggregation.
- **Hidden information leakage:** No oracle read `expected_oracles` or `ground_truth` fields. However, specs themselves were authored by maintainers and three were tuned post-hoc after pilot observations.

## Comparison fairness

Fair comparisons supported:
- Run-pinned vs spec-derived on same cases, reported as different oracle targets.
- Paired per-case outcomes (same variant evaluated by all oracles).

Unfair/unsupported comparisons:
- Claiming spec-derived is "better" without stating that run-pinned is intentionally strict and spec-derived is intentionally tolerant where spec allows.
- Claiming spec-derived oracle is fully independent/declarative while harness contains task-family hardcoded rules.
- Comparing rates as generalizable estimates with n=12 clustered tasks.

## Required fixes

1. Make trajectory constraints declarative in schema (or clearly label harness rules as benchmark-language runtime and version them).
2. Freeze specs before confirmatory runs; log any post-hoc spec changes as protocol deviations.
3. Add an oracle interface contract test: each oracle declares inputs; unit tests assert no label/expected_oracle access.
4. Report run-pinned oracles as negative controls/brittleness baselines, not as competing "specification" methods.
5. Add semantic-negative cases where output contains required keywords but is behaviorally wrong (to measure FN risk).
