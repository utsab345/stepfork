# Trajectory Evaluator Audit

**Date:** 2026-12-11  
**Scope:** `research/experiments/phase2_pilot/trajectory.py`, `harness.py`, task JSON `trajectory_contract` fields.

## What changed

- Removed task-id/family trajectory logic (`support.refund_*`, `research.*` branches) from `harness.spec_trajectory_pass`.
- Added declarative `trajectory_contract` evaluation with schema validation.
- Added unit tests (`tests/research/test_trajectory_schema.py`, 13 passing).

## Coverage achieved

- Required/forbidden calls.
- Min/max/exact counts.
- Arg equals/not-equals/in/exists/not-empty/required/forbidden.
- Before/after/immediately_before ordering.
- Exact sequence mode.
- Output-linked citation/used_docs membership constraints.

## Remaining coupling / limitations

- `harness.py` still imports Stepfork trace/evaluation types and contains benchmark-specific output-contract logic (not trajectory family branching, but still custom evaluator code).
- Output contract evaluator remains bespoke (string containment rules) and was involved in post-hoc tuning.
- The declarative schema cannot express some semantic intents (e.g., "read any doc returned by search", "used_docs must be subset of read_docs" is approximated by membership, "decision-specific reason set" lives in output contract not trajectory).
- Research tasks still depend on mock search ranking behavior.
- Support tasks encode scenario-specific expected IDs/amounts in constraints (acceptable for instance specs, not general policies).

## Safety assessment

- Invalid contracts fail with explicit `invalid trajectory contract` reason.
- Unknown keys rejected.
- No task-id conditionals in trajectory evaluator.
- Existing Phase 2 raw results untouched.

## Verdict

**Partial remediation completed.** Task-family trajectory branching removed; declarative schema in place. Not sufficient alone for confirmatory readiness because output-contract semantics and benchmark authorship/leakage issues remain.
