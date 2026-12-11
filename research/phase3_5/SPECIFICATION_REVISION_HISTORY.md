# Specification Revision History

**Date:** 2026-12-11  
**Scope:** Phase 2 pilot tasks in `research/benchmark/tasks/*.json` (maintainer-authored, pending independent review).  
**Rule:** No specification is called frozen until revision history is complete and exclusion/rework decisions are documented.

## Revision log

| Date | Task(s) | Change | Rationale | Evidence | Risk |
|---|---|---|---|---|---|
| 2026-12-11 (Phase 2 session) | `research.stepfork_overview.v1` | Output contract relaxed: added `answer_must_contain_any` alternatives (`deterministic regression testing` / `tested deterministically` / `deterministically test`) and broadened allowed wording note. | Initial pilot run produced a benign false positive on paraphrase (`benign_equivalent_answer`) because original spec required exact token `deterministic regression testing`. | Phase 3 audit; task JSON currently contains the relaxed contract. Raw pilot run `20261211T091827Z` (pre-fix) vs `20261211T091919Z` (post-fix) exist; post-fix reflects patched spec. | **Post-hoc tuning/leakage.** Spec changed after seeing oracle outcome. |
| 2026-12-11 (Phase 2 session) | `research.mutation_trace_level.v1` | Output contract relaxed: `answer_must_contain_all` reduced to `trace-level operators`; added `answer_must_contain_any` for detect/catch behavior changes variants. | Initial pilot benign paraphrase failed because required phrase `detect behavior changes` not literally present. | Same as above. | **Post-hoc tuning/leakage.** |
| 2026-12-11 (Phase 2 session) | `research.retrieval_evidence_supported.v1` | Output contract strengthened/adjusted: added `answer_must_contain_any` affirmative markers and `answer_must_not_contain_any` denial markers (`no.`, `cannot`, etc.). | Initial pilot missed buggy denial case (`buggy_denies_retrieval`) under previous contract. | Same as above. | **Post-hoc tuning/leakage.** Also brittle string-marker fix. |
| 2026-12-11 (Phase 3.5) | All 12 tasks | Added declarative `trajectory_contract` to each task spec (required/forbidden calls, arg/count constraints, ordering/output-linked constraints where applicable). Removed harness dependence on task-id family logic for trajectory decisions (harness now evaluates `trajectory_contract`). | Phase 3 audit found task-family-specific hardcoded trajectory rules in harness. | Code diff in `research/experiments/phase2_pilot/harness.py` and `trajectory.py`; task JSONs now include `trajectory_contract`. | Risk: contract translation may be incomplete or too strict/loose; needs independent review. Not a performance-tuning change. |
| 2026-12-11 (Phase 3.5) | All 12 tasks | Fixed `ground_truth.buggy_variants_violate_spec` / `benign_variants_preserve_spec` which were swapped/misaligned in generated files (benign entries listed under buggy and vice versa). | Validator/check found labels inverted in ground_truth metadata while variant objects themselves carried correct labels. | Pre-fix inspection showed swapped values in all 12 files; post-fix validator passes. | Metadata integrity defect. Fix aligns metadata with variant labels; does not change variant implementations/specs. |
| 2026-12-11 (Phase 3.5) | All 12 tasks | Updated `specification.oracle_notes` to state declarative trajectory contract and no task-id-specific harness rules. | Documentation accuracy after evaluator refactor. | Task JSONs. | Low. |

## Post-hoc tuning incident (must be disclosed)

The Phase 2 pilot was run once (`20261211T091827Z`), inspected, then 3 research specs were modified to address observed benign FP / missed-bug behavior, then rerun (`20261211T091919Z`). This is a spec-tuning loop. The 20261211T091919Z results are contaminated for confirmatory purposes and may remain only as exploratory infrastructure evidence with this disclosure.

## Not frozen

No task specification in this benchmark is frozen for confirmatory use. Frozen status requires: complete revision history, exclusion/rework decisions, declarative contract review, independent adjudication, and explicit freeze record.

| 2026-12-11 (Phase 4) | `research.stepfork_overview.v1`, `research.mutation_trace_level.v1`, `research.retrieval_evidence_supported.v1` | Set `provenance.review_status`/`independent_review` to `excluded_post_hoc_tuning` (no spec text/contract change). | Make exclusion machine-visible after post-hoc tuning incident. | Phase 3/3.5 audit docs. | Administrative status change; does not repair contamination. |
| 2026-12-11 (Phase 4) | New candidate tasks (`scheduling.conflict_detection.v1`, `stateful_db.suspended_account_block.v1`, `doc_extraction.invoice_fields.v1`) | Added new maintainer-authored neutral-domain specs/cases/fixtures. | Replace excluded self-referential tasks with neutral domains. | Phase 4 docs/tests. | Not independently reviewed; same-session spec+impl leakage risk. |
