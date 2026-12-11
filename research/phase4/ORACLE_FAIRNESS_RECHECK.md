# Oracle Fairness Recheck (Phase 4)

**Date:** 2026-12-11

## Oracles (as implemented)

| Oracle | Target | Inputs available | Privileged? | Notes |
|---|---|---|---|---|
| `exact_output_golden` | Exact output equality to reference case output | Reference observed output, candidate output | No hidden labels, but uses reference run output as target | Strictest; penalizes benign output-shape changes. Not equivalent to spec satisfaction. |
| `run_pinned_behavioral` | Stepfork evaluation against pinned reference observation | Reference observation (tool calls/output), candidate observation | Uses reference trace/observation as baseline | Measures regression against observed reference behavior; can reject benign changes. Not spec-derived. |
| `spec_output` | Declared output contract | Task spec output_contract, candidate output | No reference trace; no variant label | Depends on spec quality; string/field rules can be brittle or underconstrained. |
| `spec_trajectory` | Declared trajectory contract | Task spec trajectory_contract, candidate tool calls, candidate output for output-linked constraints | No reference trace; no variant label | Declarative schema; cannot express every semantic invariant. |
| `combined_stepfork_behavioral_spec` | Spec output + spec trajectory | Same as spec_output + spec_trajectory | No reference trace | Main candidate for spec-grounded claim; still only as good as spec. |

## Fairness checks

- No oracle receives `label`, `rationale`, `expected_oracles`, or ground_truth fields at evaluation time (harness reads variant spec but decision is based on observed behavior/contracts).
- `run_pinned_behavioral` and spec-derived oracles intentionally differ in target; reports must not equate them.
- New neutral-domain tasks use the same harness/oracle code paths as existing tasks.
- Trajectory evaluator is declarative (no task-id branching).
- Output evaluator still contains task-agnostic but bespoke string/field rule logic; this is a spec-language limitation, not per-task branching.

## Risks / non-equivalence

- Exact/run-pinned can false-positive on benign changes (observed in Phase 2 and in new benign audit-field variants).
- Spec oracles can false-negative/false-positive if spec is under/over-constrained.
- Post-hoc-tuned specs (3 excluded research tasks) contaminate any historical result interpretation for those tasks.
- Combined spec oracle is "spec-derived" only; not independent ground truth.

## Verdict

No per-task oracle leakage found in harness. Oracle targets are meaningfully different and must be reported separately. Fairness remains limited by spec quality and authorship independence.
