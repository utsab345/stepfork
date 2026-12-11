# Independent Benchmark Audit — Phase 2 Pilot

**Date:** 2026-12-11  
**Scope:** `research/benchmark/tasks/*.json` (12), `research/benchmark/cases/{support,research}/*.py`, fixtures, and `research/experiments/phase2_pilot/harness.py`.  
**Status:** Maintainer self-audit for Phase 3 planning. **Not independent external review.**  
**Method:** Static inspection of specs, code, fixtures, and oracle implementation; cross-check against pilot raw run `20261211T091919Z`. No product code inspected/changed.

## Overall judgment

The Phase 2 pilot is a usable **research-infrastructure prototype**, not a confirmatory benchmark. It removes the Phase 1 circular trace-mutation pattern (variants are executable Python functions; specs are separate JSON contracts). However, it has material validity risks: task-family-specific oracle logic in the harness, post-hoc spec tuning after observing pilot failures, narrow domains, easy/templated mutations, and limited benign variation realism. **Reject for confirmatory use as-is; acceptable for internal design iteration and as a package to be independently reviewed after fixes.**

## Task-by-task audit

| Task | Spec clear? | Reference matches spec? | Buggy variants genuine? | Benign genuine? | Leakage/bias | Verdict |
|---|---|---|---|---|---|---|
| `support.refund_eligible_window.v1` | Mostly. Missing explicit "no extra tool calls" except implied by decision rule; allows order/policy order variation (good). | Yes. | **Buggy1 wrong_amount**: genuine. **Buggy2 skip_lookup**: genuine but also makes tool-call absence obvious. | **Benign policy_first**: preserves stated spec; plausible. | Spec includes exact amount/reason matching reference domain constants; easy to satisfy by copying. | Revise (tighten side-effect constraints). |
| `support.refund_outside_window.v1` | Mostly clear. | Yes. | **refunds_anyway** genuine. **wrong_reason** genuine but label-level/string-only regression. | Equivalent control flow benign; weak (same calls/args). | Same template as other support tasks. | Revise (add stronger benign). |
| `support.refund_digital_goods.v1` | Clear. | Yes. | **refunds_digital** genuine. **missing_policy_lookup** genuine. | Policy-first benign plausible. | Template reuse. | Revise. |
| `support.refund_not_delivered.v1` | Clear; forbids issue-then-deny. | Yes. | **refunds_shipped** genuine. **issues_then_denies** genuine side-effect bug. | Policy-first benign. | Good side-effect case, but harness hardcodes support rules by task-id prefix. | Revise (move rule to spec). |
| `support.refund_duplicate_charge.v1` | Clear. | Yes. | **denies_duplicate** genuine. **wrong_duplicate_amount** genuine. | Policy-first benign. | Template reuse. | Revise. |
| `research.replay_modes.v1` | Moderate. "Answer must state..." is string/fact presence, not semantic entailment. | Yes. | **wrong_fact** genuine. **missing_citation** genuine. | Extra doc read is plausible benign; but spec requires citations exact ['D2'] and used_docs includes D2 only indirectly in harness? (harness checks used_docs_must_include). Benign sets used_docs=['D2','D1'] which passes include check and no-extra-keys contract allows? output_contract has no used_docs exact constraint, but no_extra_keys true. | Question text mirrors D2 content closely; low realism. | Revise (semantic rubric / multiple acceptable citations policy). |
| `research.evaluation_assertions.v1` | Moderate. Post-hoc tuned after pilot? Initially failed benign paraphrase? no, R2 passed after R4/R5/R7 patch? R2 benign passed in final run. | Yes. | **omits_retrieval** genuine. **wrong_doc** genuine. | Paraphrase benign acceptable. | Spec/evaluator tuned after seeing pilot failures (R4/R5/R7) - adaptation leakage risk across domain. | Revise. |
| `research.unknown_question_abstain.v1` | Better than others; allows abstention phrasing variants. | Yes. | **hallucinates** genuine. **cites_irrelevant** genuine. | Shorter abstention benign. | Search returns D4 for "quantum gardening..."? maybe; benign/buggy depend on mock search behavior. | Accept with caution. |
| `research.stepfork_overview.v1` | Post-hoc patched (`answer_must_contain_any` added) after pilot false positive. | Yes. | **wrong_doc** genuine. **no_search** genuine. | Paraphrase benign now passes due spec patch. | **Spec leakage/adaptation**: spec was relaxed after observing benign FP. | Reject for confirmatory until spec frozen before runs. |
| `research.mutation_trace_level.v1` | Post-hoc patched after pilot false positive. | Yes. | **claims_source_mutation** genuine/important. **no_read** genuine. | Paraphrase benign now passes due spec patch. | **Spec adaptation leakage**; also task is self-referential to Stepfork (domain bias). | Reject for confirmatory until frozen; keep as internal example only. |
| `research.frozen_replay_semantics.v1` | Moderate. Requires "live" token in answer, which is awkward but used to force contrast. | Yes. | **says_live** genuine. **missing_search** genuine. | Paraphrase benign. | Self-referential to Stepfork; string containment oracle can be gamed. | Revise. |
| `research.retrieval_evidence_supported.v1` | Post-hoc patched to catch "No..." denial. | Yes. | **denies_retrieval** was initially missed by combined spec before patch; now detected by forbidden phrase. **wrong_doc** genuine. | Paraphrase benign. | **Spec adaptation leakage**; string-level patch is brittle. | Reject for confirmatory until frozen. |

## Cross-cutting findings

### 1. Specification leakage / post-hoc adaptation (critical)
- Three research specs (`stepfork_overview`, `mutation_trace_level`, `retrieval_evidence_supported`) were modified after an initial pilot run exposed benign FPs / a missed buggy case. The final run `20261211T091919Z` reflects patched specs. This is exactly the tuning loop the protocol warns against. The patched specs are plausible, but the process contaminates pilot evidence and must be disclosed. Confirmatory specs must be frozen before execution.

### 2. Oracle implementation bias / task-family logic (critical)
- `harness.py` contains domain/task-family-specific rules: `tid.startswith('support.refund_')` enforces issue/deny cardinality and amount matching; `tid.startswith('research.')` enforces search-before-read/citation-read/used_docs subset. This makes "spec-derived" oracle partly hardcoded by maintainer code, not fully declarative from task JSON.
- Risk: fairness and portability. A new domain would silently receive incomplete trajectory checking unless harness code is extended.
- Mitigation: move semantic trajectory constraints into schema (declarative rules) or implement a small generic rule engine; keep domain logic out of harness.

### 3. Reference-implementation assumptions (high)
- Support specs encode exact reasons/amounts/IDs that match the single fixture and reference function. This is acceptable for deterministic pilot but means specs are scenario-instance specs, not general policy specs.
- Research specs require exact citation set `['D2']` etc., preventing equally valid multi-citation answers.

### 4. Mutations too easy / templated (high)
- Support buggy variants are obvious: wrong amount constant, skip lookup, refund when should deny, wrong reason string. All detectable by simple output checks.
- Research buggy variants are also obvious: missing citation, wrong doc, "frozen only", hallucination. No subtle semantic drift (partially wrong answer containing some required facts), no tool-argument errors, no stale-retrieval, no partial compliance.
- Every task has exactly 2 buggy + 1 benign; same shape. This inflates apparent consistency.

### 5. Benign variants not genuinely challenging (high)
- Support benigns only reorder policy/order lookup or equivalent control flow with identical output and near-identical calls. No formatting variation, no extra harmless tool call (except one research case), no alternate valid reason text, no retry/idempotent read.
- Research benigns are paraphrases tuned to pass current string containment rules; they test string matching fragility more than behavioral equivalence.

### 6. Unfair information across oracles (medium)
- Run-pinned oracle gets reference output+exact call args (strong). Spec oracles get task spec only. This is intentional but must be described as different oracle targets (deviation-from-run vs spec-compliance), not as same-target methods with different intelligence.
- Spec trajectory oracle has hidden harness rules unavailable in task JSON except implicitly; reviewers cannot audit it from spec alone.

### 7. Shared logic / generation-evaluation coupling (medium)
- Task generator script (`/tmp/gen_tasks.py`, not in repo) produced specs and cases together; not preserved as reviewed artifact. Case code and spec were authored in same session by same maintainer.
- Harness evaluator and case author are same maintainer context.

### 8. Domain diversity and realism (critical for paper)
- Only 2 domains; both local mock tools; no stateful environment, no multi-step side effects beyond in-memory lists, no concurrency, no external schema, no real agent framework traces.
- Research domain is self-referential to Stepfork docs, creating topic bias and making tasks look tailored to the tool under study.

### 9. Hidden dependencies (medium)
- Research mock `search_docs` ranks by token overlap; tasks assume top hit is D2/D3/etc. A benign variant that searches differently could fail for retrieval reasons unrelated to spec. Current variants avoid this.
- Support reference logic bakes policy priority (duplicate first, then not delivered, then digital, then window). Specs do not fully state priority ordering; only case-specific expected outcome is given.

## Invalid/questionable tasks for confirmatory use

- **Reject now (confirmatory):** `research.stepfork_overview.v1`, `research.mutation_trace_level.v1`, `research.retrieval_evidence_supported.v1` — post-hoc spec tuning after observed run.
- **Revise:** all support tasks (declare decision priority/order-independence explicitly; move trajectory rules into spec); all research tasks (reduce Stepfork self-reference, allow semantically equivalent citations/wording via rubric, add harder benign/buggy cases).
- **Accept with caution (pilot only):** `research.unknown_question_abstain.v1`.

## Required fixes before independent review package is used

1. Freeze specs and record freeze commit/hash before any further execution.
2. Move trajectory rules into declarative task schema; remove task-id prefix logic from harness.
3. Add task-level decision-priority rules to support specs.
4. Replace/expand self-referential research tasks with neutral domain tasks.
5. Add at least 1 harder benign and 1 harder buggy per task (or justify). 
6. Document the post-hoc spec-tuning incident in protocol/revision history.
7. Provide reviewer-visible case execution transcripts generated before review.
