# Sample Size / Precision Plan

**Date:** 2026-12-11  
**Status:** Planning only. No power calculation performed. No fabricated statistical evidence.

## Current pilot (not a basis for confirmatory power claim)

- 12 tasks, 2 domains, 1 maintainer author.
- 24 buggy variant-cases, 12 benign variant-cases total (2 buggy + 1 benign per task).
- Post-hoc spec tuning occurred for 3 tasks before final pilot run.
- Clustered structure: variants nested within tasks; tasks nested within domains.

Because of tuning, small N, and clustering, Phase 2 cannot provide unbiased variance estimates for a confirmatory power calculation.

## What is needed before a justified sample size

1. **Untuned pilot**: freeze specs, run once, no post-hoc edits.
2. **Task-level variance estimates** for primary endpoints:
   - per-task fault detection rate (spec-derived combined oracle)
   - per-task false-positive rate
   - per-task paired difference vs run-pinned control
3. **Minimum practically meaningful effect** (predeclared): e.g. FP rate reduction of 20 percentage points with detection >=90%, or as justified by domain.
4. **Acceptable CI width** for task-level mean rates/differences.
5. **Attrition/invalid-case allowance** (tasks excluded by review/invalid execution).
6. **Domain balance constraint** (avoid one domain dominating).

## Practical targets (not statistically justified)

| Item | Minimum feasible | Preferred | Rationale |
|---|---:|---:|---|
| Tasks total | 24 | 40+ | 24 gives 4-5 tasks/domain across 5-6 domains; still small for bootstrap CIs |
| Domains | 4 | 5-6 | Reduces single-domain artifact |
| Buggy variants per task | 2 | 3-4 | Cover output, trajectory, state/side-effect, argument classes |
| Benign variants per task | 2 | 2-3 | Include call-order, formatting/paraphrase, harmless extra read/retry |
| Independent reviewers | 2 | 3 | Allows adjudication/tie-break |
| Independent task authors (or author/reviewer separation) | 2 teams | 3+ | Reduces single-author bias |
| Repetitions (deterministic) | 1 + 3 stability reruns | same | Detect harness nondeterminism |

## Statistical reporting constraints

- Use task as cluster unit.
- Report task-level means and 95% task-cluster bootstrap CIs only when >=10 independent accepted tasks remain.
- For <20 tasks, label estimates as low-precision exploratory.
- No claim of adequate power without preregistered variance/CI-width calculation.

## Decision rule

Do not start confirmatory run until: (a) untuned pilot variance estimates exist, (b) minimum meaningful effect and CI width are preregistered, (c) required N is computed and justified, (d) task set passes independent review.
