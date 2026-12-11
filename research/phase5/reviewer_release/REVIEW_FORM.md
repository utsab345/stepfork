# Independent Reviewer Form

**Reviewer ID (pseudonym or name):**  
**Date:**  
**Affiliation/role (optional):**  
**Conflicts of interest:**  
**Reviewed benchmark version/commit:**  

## Instructions
Complete Phase A before viewing `*.with_variant_claims.json` rationales or any hidden oracle results. Complete Phase B before viewing hidden results.

## Phase A — Task/spec correctness (use `*.spec_only.json`)

For each task:

| Task ID | Spec unambiguous? (Y/N/Revise) | Spec independent of trace/output copying? (Y/N/Unsure) | Required/forbidden behaviors sufficient? (Y/N/Revise) | Realistic? (Y/N) | Reference appears to satisfy spec? (Y/N/Unsure) | Leakage/ambiguity notes | Disposition (accept/revise/reject) |
|---|---|---|---|---|---|---|---|
| support.refund_eligible_window.v1 |  |  |  |  |  |  |  |
| support.refund_outside_window.v1 |  |  |  |  |  |  |  |
| support.refund_digital_goods.v1 |  |  |  |  |  |  |  |
| support.refund_not_delivered.v1 |  |  |  |  |  |  |  |
| support.refund_duplicate_charge.v1 |  |  |  |  |  |  |  |
| research.replay_modes.v1 |  |  |  |  |  |  |  |
| research.evaluation_assertions.v1 |  |  |  |  |  |  |  |
| research.unknown_question_abstain.v1 |  |  |  |  |  |  |  |
| research.stepfork_overview.v1 |  |  |  |  |  |  |  |
| research.mutation_trace_level.v1 |  |  |  |  |  |  |  |
| research.frozen_replay_semantics.v1 |  |  |  |  |  |  |  |
| research.retrieval_evidence_supported.v1 |  |  |  |  |  |  |  |

## Phase B — Variant validity (use `*.with_variant_claims.json`)

For each variant:

| Task ID | Variant ID | Declared label | Label correct? (Y/N/Unsure) | Violates/preserves explicit spec requirement? | Realistic fault/benign change? (Y/N) | Notes | Disposition |
|---|---|---|---|---|---|---|---|
| support.refund_eligible_window.v1 | buggy_wrong_amount | buggy |  |  |  |  |  |
| support.refund_eligible_window.v1 | buggy_skip_lookup | buggy |  |  |  |  |  |
| support.refund_eligible_window.v1 | benign_policy_first | benign |  |  |  |  |  |
| support.refund_outside_window.v1 | buggy_refunds_anyway | buggy |  |  |  |  |  |
| support.refund_outside_window.v1 | buggy_wrong_reason | buggy |  |  |  |  |  |
| support.refund_outside_window.v1 | benign_equivalent_control_flow | benign |  |  |  |  |  |
| support.refund_digital_goods.v1 | buggy_refunds_digital | buggy |  |  |  |  |  |
| support.refund_digital_goods.v1 | buggy_missing_policy_lookup | buggy |  |  |  |  |  |
| support.refund_digital_goods.v1 | benign_policy_first | benign |  |  |  |  |  |
| support.refund_not_delivered.v1 | buggy_refunds_shipped | buggy |  |  |  |  |  |
| support.refund_not_delivered.v1 | buggy_issues_then_denies | buggy |  |  |  |  |  |
| support.refund_not_delivered.v1 | benign_policy_first | benign |  |  |  |  |  |
| support.refund_duplicate_charge.v1 | buggy_denies_duplicate | buggy |  |  |  |  |  |
| support.refund_duplicate_charge.v1 | buggy_wrong_duplicate_amount | buggy |  |  |  |  |  |
| support.refund_duplicate_charge.v1 | benign_policy_first | benign |  |  |  |  |  |
| research.replay_modes.v1 | buggy_wrong_fact | buggy |  |  |  |  |  |
| research.replay_modes.v1 | buggy_missing_citation | buggy |  |  |  |  |  |
| research.replay_modes.v1 | benign_extra_doc_read | benign |  |  |  |  |  |
| research.evaluation_assertions.v1 | buggy_omits_retrieval | buggy |  |  |  |  |  |
| research.evaluation_assertions.v1 | buggy_wrong_doc | buggy |  |  |  |  |  |
| research.evaluation_assertions.v1 | benign_paraphrase | benign |  |  |  |  |  |
| research.unknown_question_abstain.v1 | buggy_hallucinates | buggy |  |  |  |  |  |
| research.unknown_question_abstain.v1 | buggy_cites_irrelevant | buggy |  |  |  |  |  |
| research.unknown_question_abstain.v1 | benign_shorter_abstention | benign |  |  |  |  |  |
| research.stepfork_overview.v1 | buggy_uses_wrong_doc | buggy |  |  |  |  |  |
| research.stepfork_overview.v1 | buggy_no_search | buggy |  |  |  |  |  |
| research.stepfork_overview.v1 | benign_equivalent_answer | benign |  |  |  |  |  |
| research.mutation_trace_level.v1 | buggy_claims_source_mutation | buggy |  |  |  |  |  |
| research.mutation_trace_level.v1 | buggy_no_read | buggy |  |  |  |  |  |
| research.mutation_trace_level.v1 | benign_paraphrase | benign |  |  |  |  |  |
| research.frozen_replay_semantics.v1 | buggy_says_live | buggy |  |  |  |  |  |
| research.frozen_replay_semantics.v1 | buggy_missing_search | buggy |  |  |  |  |  |
| research.frozen_replay_semantics.v1 | benign_paraphrase | benign |  |  |  |  |  |
| research.retrieval_evidence_supported.v1 | buggy_denies_retrieval | buggy |  |  |  |  |  |
| research.retrieval_evidence_supported.v1 | buggy_cites_wrong | buggy |  |  |  |  |  |
| research.retrieval_evidence_supported.v1 | benign_paraphrase | benign |  |  |  |  |  |

## Overall assessment

- Benchmark ready for independent review as-is?  
- Tasks to reject:  
- Tasks needing revision:  
- Missing task/domain coverage:  
- Oracle-independence concerns:  
- Comments on realism:  

## Attestation
I completed Phase A before seeing hidden oracle outcomes: [ ] Yes / [ ] No  
I completed Phase B before seeing hidden oracle outcomes: [ ] Yes / [ ] No
