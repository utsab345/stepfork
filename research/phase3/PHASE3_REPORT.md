# Phase 3 Report — Independent Validation Readiness

**Date:** 2026-12-11  
**Scope:** Phase 2 pilot benchmark/protocol/harness audit; reviewer package; protocol v2 draft; real-world validity and claims audit.  
**No product code changed. No Phase 2 raw results overwritten. No external review performed. No confirmatory experiment run.**

## 1. Overall benchmark quality

**Prototype quality: moderate for infrastructure, low for confirmatory evidence.** The Phase 2 pilot successfully demonstrates an executable, deterministic, non-trace-mutation benchmark harness with separate specs and variant implementations. It is **not** scientifically defensible as confirmatory evidence due to maintainer authorship, post-hoc spec tuning, small clustered sample, narrow domains, and harness-embedded task-family trajectory rules.

## 2. Invalid or questionable tasks

| Task | Status | Reason |
|---|---|---|
| `research.stepfork_overview.v1` | Reject for confirmatory | Spec patched after pilot benign FP (post-hoc adaptation). |
| `research.mutation_trace_level.v1` | Reject for confirmatory | Spec patched after pilot benign FP; self-referential to Stepfork. |
| `research.retrieval_evidence_supported.v1` | Reject for confirmatory | Spec patched after missed buggy case; brittle string rule. |
| All other 9 tasks | Revise before confirmatory | Valid as pilot prototypes but need frozen specs, declarative trajectory rules, harder benign/buggy variants, and independent adjudication. |

## 3. Required corrections

1. **Freeze specs before runs**; version any post-hoc change and exclude affected runs from confirmatory claims.
2. **Move trajectory rules into schema/harness-generic rule engine**; remove `support.refund_*` / `research.*` hardcoded branches or version them as explicit benchmark language.
3. **Expand/replace self-referential research tasks** with neutral domains.
4. **Strengthen variants**: add realistic benign variations (formatting, alternate valid path, harmless extra call with spec allowance) and harder regressions (partial semantic errors, wrong arg with plausible output, state side-effect bugs).
5. **Declare support decision priority/order constraints** explicitly in specs.
6. **Record provenance of spec changes** (including this pilot tuning incident).
7. **Independent review of all included tasks/labels** before confirmatory execution.

## 4. External review readiness

**Ready for independent review process design:** yes (package created).  
**Ready to send as-is for a high-confidence adjudication:** partially. The package exists (`research/phase3/reviewer_package/`), but reviewers should be warned about known post-hoc spec tuning and harness-coupled trajectory rules. Fix items 1-6 above first for a clean review round.

## 5. Oracle fairness findings

- Five oracles evaluate same observed case executions; labels not used in decisions. Good.
- Run-pinned and spec-derived conditions test different targets and must be reported as such.
- **Fairness gap:** `spec_trajectory` / combined spec are partly hardcoded by task-family in harness, so "spec-derived" is overstated.
- **Leakage risk:** 3 specs tuned after pilot observations.
- See `research/phase3/ORACLE_FAIRNESS_AUDIT.md`.

## 6. Statistical readiness

**Not ready.** 12 clustered maintainer-authored tasks, 1 benign + 2 buggy per task, no independent adjudication, post-hoc spec tuning. No power/precision justification. Protocol V2 draft defines task-cluster bootstrap and minimum reporting rules, but sample size remains unjustified.

## 7. Real-world validity

**Low currently.** Synthetic local mocks only. Need at least a subset from reproducible real bug-fix histories or independently implemented agents with license/provenance checks. See `research/phase3/REAL_WORLD_VALIDITY.md`.

## 8. Prioritized next steps

1. Fix schema/harness coupling (declarative trajectory rules) and freeze spec format.
2. Revise/rebuild task set (remove/rework 3 flagged research tasks; add 2-3 new domains).
3. Create fresh pilot for variance estimation (no post-hoc tuning) with frozen specs.
4. Run independent review (>=2 reviewers) using package; adjudicate and version tasks.
5. Preregister Protocol V2 with justified N and primary endpoints.
6. Execute confirmatory run only on accepted frozen tasks.

## 9. Go/no-go for confirmatory experimentation

**GO for independent review:** Yes, after applying corrections 1,2,6 and clearly marking post-hoc-tuned tasks as excluded/revised.  
**GO for confirmatory experiment:** **No.**  

Must fix first: spec freeze + revision history, harness rule declarativity, task/domain expansion, independent label adjudication, and a justified sample-size/precision plan based on an untuned pilot.
