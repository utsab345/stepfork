# Evaluator Neutrality Audit (Phase 5)

**Date:** 2026-12-11  
**Scope:** `research/experiments/phase2_pilot/harness.py`, `research/experiments/phase2_pilot/trajectory.py`.

## Checks

| Check | Result | Evidence |
|---|---|---|
| No task-ID branching in trajectory evaluator | Pass | `trajectory.py` has no task-id/domain conditionals; operates on contract + calls + runtime output only. |
| No task-family branching in harness trajectory path | Pass | `spec_trajectory_pass()` delegates to `evaluate_trajectory(contract, calls, runtime_output=...)`. |
| No domain-specific hidden logic | Pass (limited scope) | Harness output evaluator uses generic contract keys (`required_keys`, `exact`, `field_equals`, `field_types`, `status_must_be`, `missing_fields_max`, `used_docs_must_equal`, answer contains rules). No domain names. |
| No expected-result leakage into evaluator inputs | Pass | Evaluators receive observed output/calls and spec contract; they do not receive `expected_oracles`, `label`, or ground-truth fields. |
| Identical execution boundary across tasks | Pass | `evaluate_case()` runs same oracle list for all tasks. |
| Missing/malformed field handling | Pass (basic) | Missing keys/type mismatches return fail with reason; invalid trajectory contracts fail with schema errors. |
| Alternative/repeated tool calls | Partial | Repeated calls supported by count constraints; all matching calls checked for arg constraints. Alternatives/OR sequences not expressible except by omitting exact sequence. |
| Output-linked constraints | Partial | Membership/subset checks only; no richer semantic predicate. |

## Remaining assumptions / risks

- Output-contract language is bespoke and string-oriented for answer checks (`answer_must_contain_*`), which is brittle and was involved in the Phase 2 post-hoc tuning incident.
- `required_calls` means "present at least once"; stricter semantics must be encoded via `call_constraints`.
- `evaluate_case()` still computes run-pinned/exact oracles from reference observation (by design) — different target than spec-derived oracles.
- Harness imports Stepfork internals (`EvaluationSpec`, `Observation`, trace types) coupling evaluation to local package version.

## Tests added

- `tests/research/test_trajectory_schema.py` (13 tests) — schema/constraint behavior.
- `tests/research/test_output_contract_generic.py` (5 tests) — generic output-contract behavior.
- `tests/research/test_phase4_candidate_tasks.py` (4 tests) — candidate tasks pass/fail as expected by combined spec.

Total research tests passing: 22.
