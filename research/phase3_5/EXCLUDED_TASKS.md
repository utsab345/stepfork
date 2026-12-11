# Excluded / Rework Decisions (Phase 3.5)

**Date:** 2026-12-11  
**Status:** Maintainer proposal only. No independent adjudication.

## Post-hoc tuned tasks (Phase 3 flagged)

| Task | Issue | Can repair without changing underlying behavior? | Decision | Rationale |
|---|---|---|---|---|
| `research.stepfork_overview.v1` | Output contract relaxed after benign FP observed in pilot run. | Partially. The underlying required behavior (search, read D1, cite D1, state trace/replay/deterministic regression-testing intent) is defensible, but the acceptable-phrasing boundary was tuned post-hoc. | **Exclude from confirmatory set; retain as non-confirmatory pilot example only.** | Repair would require a fresh spec authored/reviewed without reference to observed oracle outcomes, plus new benign paraphrases not tuned against the evaluator. Current version is contaminated by tuning loop. |
| `research.mutation_trace_level.v1` | Output contract relaxed after benign FP observed in pilot run. | Partially. Core behavior is defensible (trace-level operators; detect/catch behavior changes; cite D5). Phrasing boundary tuned post-hoc. | **Exclude from confirmatory set; retain as non-confirmatory pilot example only.** | Same as above; also self-referential to Stepfork (domain bias). |
| `research.retrieval_evidence_supported.v1` | Contract adjusted after missed buggy denial case. | Partially. Underlying behavior is defensible, but denial markers were added post-hoc. | **Exclude from confirmatory set; retain as non-confirmatory pilot example only.** | Post-hoc fix for missed bug is a direct tuning signal. Needs fresh independent spec/review. |

## Other tasks

| Task | Decision | Rationale |
|---|---|---|
| `support.refund_*` (5) | **Revise before confirmatory use** | Specs are plausible but templated; benign variants weak; decision priority not fully explicit in prose; need independent review and stronger variants. |
| `research.replay_modes.v1`, `research.evaluation_assertions.v1`, `research.frozen_replay_semantics.v1` | **Revise before confirmatory use** | Self-referential to Stepfork and string-containment brittle; no post-hoc tuning recorded in this pass but same authoring session risk. |
| `research.unknown_question_abstain.v1` | **Revise/retain candidate** | Cleaner abstention contract; still synthetic and self-adjacent domain. Needs independent review. |

## Replacement strategy

Do not replace the 3 excluded tasks with more Stepfork-doc QA variants. Replace with neutral-domain tasks (scheduling/DB-API/document extraction) only after fresh spec authoring and review. No replacement tasks added in this pass to avoid inflating benchmark with weak examples.
