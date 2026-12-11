# Research Claims Audit

**Date:** 2026-12-11  
**Scope:** What the current Phase 2 pilot can and cannot support.

## Claim table

| Claim | Evidence | Limitations | Allowed paper wording |
|---|---|---|---|
| Stepfork can execute deterministic local benchmark cases and evaluate multiple oracle conditions on the same variants. | Phase 2 harness/cases run (`20261211T091919Z`), raw results/metadata/analysis produced. | Single-machine maintainer run; no independent reproduction. | "We implemented a deterministic pilot harness that executes reference, buggy, and benign variants and records per-oracle decisions." |
| The pilot compared five oracle conditions (2 run-pinned, 3 spec-derived). | `harness.py`, `summary.json`, `analysis.json`. | Spec-derived trajectory has task-family hardcoded rules; not fully declarative. | "We evaluated two run-pinned controls and three specification-derived oracle conditions on the same pilot cases." |
| Run-pinned oracles showed high false positives on pilot benign variants. | Run-pinned behavioral 11/12 FP; exact output golden 7/12 FP (pilot run). | 12-task maintainer-authored pilot; benign variants narrow; post-hoc spec tuning occurred. | "In this maintainer-authored pilot, run-pinned controls rejected most benign variants (11/12 and 7/12), illustrating brittleness to benign changes." |
| Combined spec-derived oracle detected pilot buggy variants with no benign false positives. | Combined spec 24/24 buggy detected, 0/12 FP (pilot run). | Same limitations; specs tuned after earlier run; obvious mutants; small sample. | "In the same pilot, the combined specification-derived oracle accepted all benign variants and rejected all buggy variants; this result is exploratory and may reflect pilot simplicity/spec tuning." |
| Specification output and trajectory checks contribute differently. | Spec-output 20/24; spec-trajectory 7/24; combined 24/24. | Task design determines which bugs are visible to each oracle; not general. | "Pilot results suggest output and trajectory checks can catch different fault classes, but the contribution depends on task/spec design." |
| The benchmark is non-circular relative to the old trace-mutation benchmark. | Cases are executable Python variants; specs are JSON contracts; no trace JSON mutation used as "agent bug". | Specs still maintainer-authored and some post-hoc tuned; harness contains family-specific rules. | "The pilot replaces trace-mutation fixtures with executable variants and separate task specifications, reducing the specific circularity identified in the Phase 1 audit." |
| The score command proves specification grounding. | No valid evidence. `score` compares expectation to mutant outputs (equality-to-run logic). | Not evaluated in this pilot as proof; by design cannot establish spec provenance. | **Do not claim.** Allowed: "The existing score diagnostic measures expectation behavior against mutants and must not be interpreted as proof of specification provenance." |
| Stepfork is superior to other agent testing tools. | No comparative evidence. | No external baselines run end-to-end; pilot not confirmatory. | **Do not claim.** Allowed: "This pilot does not compare Stepfork with external tools and does not support superiority claims." |
| The benchmark represents production agents. | No. Synthetic local mocks. | No real-world incidents, no live agent deployments. | **Do not claim.** Allowed: "Tasks are synthetic deterministic pilot cases and may not represent production agent failures." |
| Results are publishable confirmatory evidence. | No. | No independent review, no preregistration, small N, tuning leakage. | **Do not claim.** Allowed: "Results are exploratory infrastructure results for Phase 2/3 planning." |

## Forbidden claims (current state)

- "Stepfork detects regressions better than baselines" (no baseline study).
- "Specification-derived testing is proven superior" (pilot only, tuned).
- "The benchmark is independently validated" (no reviewers).
- "The score command validates specifications" (wrong construct).
- "Production-ready empirical evidence" (not true).

## Minimum evidence needed for stronger claims

- Frozen preregistered protocol and untuned benchmark.
- >=2 independent reviewers with recorded adjudication.
- Adequate task-level sample with CI/precision justification.
- Realistic bug/benign variants (including real-world subset).
- End-to-end baseline comparisons.
- Reproducible independent rerun.
