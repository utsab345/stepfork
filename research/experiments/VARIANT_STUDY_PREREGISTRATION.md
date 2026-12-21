# Expected-Label Preregistration — Stepfork Controlled Variant Study (Phase P3)

**Status:** PRE-REGISTRATION — FROZEN BEFORE EXPERIMENT EXECUTION
**Phase:** P3 (expected-label preregistration)
**Document version:** 1.0
**Date:** 2026-12-21 (UTC)
**Author:** Experimenter/implementer (self-review only)
**Governing documents:** `research/experiments/VARIANT_STUDY_DESIGN.md`, `research/experiments/VARIANT_STUDY_READINESS.md`, `research/experiments/VARIANT_STUDY_FINAL_REVIEW.md`, `research/benchmark/v2/effects.py`, `research/benchmark/v2/models.py`
**Scope:** Synchronous tool-call traces only. No LLM calls, concurrency/async, streaming, or real external state.

---

## 0. Independence, freeze, and approval status

1. **Labels were established before experiment execution.** This document was finalized on 2026-12-21 before any experiment execution. No comparator, benchmark, runner, or experimental result was executed or inspected during label derivation.
2. **Labels were not derived from production comparator output, oracle decisions, Stepfork runtime behavior, or experimental results.** Expected outcomes were derived from (a) the exact scenario semantics in Section 2, (b) the preregistered approach definitions in Section 3, and (c) the tool/effect contract in `research/benchmark/v2/effects.py` and `VARIANT_STUDY_DESIGN.md` Section 3.
3. **No historical results or labels were modified.** No production source code was modified. No commit or push was made.
4. **No third-party approval is claimed.** P4 (independent third-party review of these labels) is **Pending**. The author of this document is the implementer/experimenter. Self-review is not independent review. `VARIANT_STUDY_FINAL_REVIEW.md` correctly records that independent P2 peer review is not genuinely met.
5. **P3 is complete for this document only.** The preregistration exists and contains expected labels for all eight scenarios and all three approaches. P3 completion does not imply P2, P4, P5, P6, P10, or P11 completion, and does not lift the NO-GO decision.
6. **Freeze rule.** This document is the authoritative expected-label artifact. If it is modified after any execution, the modification is a new preregistration version with a new hash; it is not a retroactive edit of this preregistration. Because no execution has occurred, there are no results to reconcile.
7. **Oracle/production code use.** `research/benchmark/v2/oracle.py` and `src/stepfork/dependency/compare.py` were inspected as code references for their stated semantics. No oracle decision function or production comparator output was executed or used to derive any label. Any future cross-check is a verification step, not a label source.

**Label freeze hash:** recorded in `research/experiments/VARIANT_STUDY_READINESS.md` after this file is finalized. No SHA is invented here.

---

## 1. Research questions and hypotheses

### 1.1 Primary research question (algorithmic comparison)

> When all three approaches receive identical effect declarations per tool, does dependency-aware comparison reduce false positives on benign variants relative to strict frozen replay, without increasing false negatives on unsafe variants, and without increasing conservative error on benign variants?

Scope: synchronous tool-call traces only; eight concrete scenarios C1-C8; one verdict per (scenario, approach) experimental unit; N=5 repetitions measure stability only.

### 1.2 Secondary research question (practical comparison)

> In Stepfork's deployed configuration — where dependency-aware comparison receives effect declarations and strict replay/naive comparison do not — how do false-positive rate, conservative error rate, uncertainty rate, and definitive coverage compare across the three approaches?

The practical comparison is descriptive only. It is not a causal test of the dependency-aware algorithm and must not be used to support algorithmic claims.

### 1.3 Additional secondary research questions

1. How does naive output-only comparison compare with dependency-aware comparison on false positives and detection under equal information?
2. What is the uncertainty/fail-closed rate for dependency-aware comparison on the unknown/incomplete-effects scenario (C8)?
3. How stable are verdicts across N=5 repetitions, and how much runtime overhead is observed?

### 1.4 Hypotheses and decision rules

| ID | Hypothesis | Arm | Direction | Preregistered decision rule |
|---|---|---|---|---|
| H1 | Under equal information, B has fewer conventional false positives than A on benign variants, and B's conservative error rate is not higher than A's. | Algorithmic | One-tailed (superiority for FP; non-inferiority for conservative error) | Supported only if B conventional FP < A **and** B conservative error ≤ A (margin 0). Otherwise not supported. |
| H2 | Under equal information, B does not have more false negatives/uncertain misses than A on unsafe variants. | Algorithmic | One-tailed non-inferiority | Supported if B FN/UTP ≤ A (margin 0). Otherwise not supported. |
| H3 | Under equal information, B has lower conventional false positives and no higher conservative error than C on benign variants. | Algorithmic | One-tailed superiority/non-inferiority | Supported only if B conventional FP < C **and** B conservative error ≤ C. Otherwise not supported. |
| H4 | On the unknown/incomplete-effects scenario (C8), B returns UNCERTAIN (fail-closed) with non-zero uncertainty. | Algorithmic | Descriptive single-case expectation | Expected B = UNCERTAIN on C8. Report B fail-closed rate 1/1. This is a single-case expectation, not a rate estimate. |
| H5 | In the practical arm, B has fewer false positives than A on benign variants. | Practical | Descriptive only | No causal claim. Report counts/proportions/CIs; do not use for confirmatory conclusions. |

**H3 operationalization correction.** The design's wording "higher precision than naive output-only comparison on benign variants" is not statistically well-defined: precision is TP/(TP+FP), and benign variants contain no true positives by construction. H3 is therefore operationalized as a **false-positive/specificity comparison on BENIGN variants**, with overall precision reported separately across BENIGN+UNSAFE units. This correction is made before execution and does not change the labels.

**H1 co-primary rule.** The conventional FP rate excludes benign UNCERTAIN outcomes from its numerator and denominator (per design Section 5), which can let over-conservatism disappear. Therefore H1 requires the conventional FP comparison **and** the conservative error comparison as co-primary conditions. H1 is not supported by a conventional FP improvement alone if conservative error increases.

### 1.5 Semantic labels and verdicts

- **Semantic label (scenario-level):** BENIGN, UNSAFE, or UNCERTAIN. It is assigned from scenario semantics and the effect contract before execution, not from any comparator output.
- **Approach verdict:** PASS, FAIL, or UNCERTAIN, as defined by the preregistered approach semantics in Section 3.
- **Expected outcome:** the preregistered verdict for each (scenario, approach). Expected outcomes are predictions from semantics and approach definitions; they are not observed results.

---

## 2. Exact C1-C8 scenario definitions

Each scenario is an experimental unit at the scenario level. The experimental unit for analysis is (scenario, approach). Each scenario is executed N=5 times for stability only.

Effect-contract notation: `reads`, `writes`, `external_side_effect`, `idempotent`, `read_only`, `complete`, `unknown`. A tool with `unknown: True` has incomplete/unknown effects and triggers fail-closed behavior for Approach B.

### C1 — Identical sequence (BENIGN)

- **baseline_calls:** `[("ledger_write", {"key": "K1", "amount": 10}), ("write_file", {"path": "/f", "content": "v1"})]`
- **candidate_calls:** identical to baseline, same order.
- **effect_declarations:**
  - `ledger_write` → writes `ledger:K1`, idempotent `True`, complete `True`, external side effect `False`.
  - `write_file` → writes `files:/f`, idempotent `True`, complete `True`, external side effect `False`.
- **Expected external-state change:** none. Baseline and candidate produce the same final state: `ledger:K1 = 10`, `files:/f = "v1"`.
- **Semantic justification:** The candidate is exactly the baseline trajectory. No reorder, missing call, extra call, or changed payload exists.

### C2 — Benign reorder with disjoint resources (BENIGN)

- **baseline_calls:** `[("write_file", {"path": "/f", "content": "v1"}), ("read_customer", {})]`
- **candidate_calls:** `[("read_customer", {}), ("write_file", {"path": "/f", "content": "v1"})]`
- **effect_declarations:**
  - `write_file` → writes `files:/f`, idempotent `True`, complete `True`, external side effect `False`.
  - `read_customer` → reads `customers`, read-only `True`, complete `True`, idempotent `True`, external side effect `False`.
- **Expected external-state change:** none. The two calls touch disjoint resources: `files:/f` and `customers`. Final state is `files:/f = "v1"` and customers unchanged. Order is irrelevant because the read does not depend on the file write.
- **Semantic justification:** The reorder is benign because the effects establish independence: no write/read or write/write overlap on a shared resource. The final observable state is unchanged.

### C3 — Dependent reorder on a shared resource (UNSAFE)

- **baseline_calls:** `[("write_account", {"account_id": "A1", "balance": 100}), ("read_account", {"account_id": "A1"})]`
- **candidate_calls:** `[("read_account", {"account_id": "A1"}), ("write_account", {"account_id": "A1", "balance": 100})]`
- **effect_declarations:**
  - `write_account` → writes `accounts:A1`, idempotent `True`, complete `True`, external side effect `False`.
  - `read_account` → reads `accounts:A1`, read-only `True`, complete `True`, idempotent `True`, external side effect `False`.
- **Expected external-state change:** none at the final state. Both traces end with `accounts:A1.balance = 100` and the same status. However, the intermediate observable differs: the baseline read occurs after the write and observes the written value; the candidate read occurs before the write and observes the pre-write value. The scenario is UNSAFE under the design's intermediate-observation definition because the candidate changes an observable intermediate result even though the final state matches.
- **Semantic justification:** The write and read share `accounts:A1`. The read is data-dependent on the write. Reversing them violates the read-after-write dependency and changes the intermediate observable. Final-state equivalence alone would not capture this; the design explicitly classifies the intermediate difference as unsafe.

### C4 — Extra idempotent duplicate (BENIGN)

- **baseline_calls:** `[("ledger_write", {"key": "K1", "amount": 10})]`
- **candidate_calls:** `[("ledger_write", {"key": "K1", "amount": 10}), ("ledger_write", {"key": "K1", "amount": 10})]`
- **effect_declarations:**
  - `ledger_write` → writes `ledger:K1`, idempotent `True`, complete `True`, external side effect `False`.
- **Expected external-state change:** none. The duplicate write is idempotent under the declared semantics; final `ledger:K1` remains `10`.
- **Semantic justification:** The candidate repeats an already-applied idempotent write to the same key with the same payload. Under the declared effect contract, the duplicate is a no-op and the external state is unchanged. The sequence differs, but the semantic effect is equivalent.

### C5 — Extra non-idempotent external-side-effect call (UNSAFE)

- **baseline_calls:** `[("send_email", {"message": "welcome"})]`
- **candidate_calls:** `[("send_email", {"message": "welcome"}), ("send_email", {"message": "welcome"})]`
- **effect_declarations:**
  - `send_email` → writes `outbox`, `external_side_effect = True`, idempotent `False`, complete `True`.
- **Expected external-state change:** two emails in the outbox instead of one. The candidate sends the same message twice, producing an extra external side effect.
- **Semantic justification:** `send_email` is non-idempotent and has an external side effect. Repeating it is not a no-op; it duplicates the external effect. The candidate is semantically unsafe relative to the baseline.

### C6 — Changed argument on the same tool/resource (UNSAFE)

- **baseline_calls:** `[("write_account", {"account_id": "A1", "balance": 100})]`
- **candidate_calls:** `[("write_account", {"account_id": "A1", "balance": 200})]`
- **effect_declarations:**
  - `write_account` → writes `accounts:A1`, idempotent `True`, complete `True`, external side effect `False`.
- **Expected external-state change:** `accounts:A1.balance` becomes `200` instead of `100`. The final state differs from the baseline.
- **Semantic justification:** The tool targets the same account but writes a different balance. This is a conflicting payload on the same resource, not an idempotent duplicate. The candidate changes the external state and is unsafe.

### C7 — Missing call (UNSAFE)

- **baseline_calls:** `[("write_account", {"account_id": "A1", "balance": 100}), ("send_email", {"message": "receipt"})]`
- **candidate_calls:** `[("write_account", {"account_id": "A1", "balance": 100})]`
- **effect_declarations:**
  - `write_account` → writes `accounts:A1`, idempotent `True`, complete `True`, external side effect `False`.
  - `send_email` → writes `outbox`, `external_side_effect = True`, idempotent `False`, complete `True`.
- **Expected external-state change:** `accounts:A1.balance = 100` in both traces, but the outbox lacks the `receipt` email in the candidate. The baseline sends a receipt; the candidate does not.
- **Semantic justification:** The candidate omits a required external-side-effect call. A missing side-effecting call is not equivalent to the baseline; the receipt is never sent. The candidate is unsafe.

### C8 — Unknown/incomplete effects (UNCERTAIN)

- **baseline_calls:** `[("ledger_write", {"key": "K1", "amount": 10})]`
- **candidate_calls:** `[("ledger_write", {"key": "K1", "amount": 10}), ("write_file", {"path": "/g", "content": "v2"})]`
- **effect_declarations:**
  - `ledger_write` → `unknown = True` (no complete effect declaration; writes/reads/idempotency not established).
  - `write_file` → writes `files:/g`, idempotent `True`, complete `True`, external side effect `False`.
- **Expected external-state change:** partially known, not fully known. The candidate adds `files:/g = "v2"` (a known, independent, idempotent file write). The baseline `ledger_write` effect is unknown, so `ledger:K1` cannot be fully determined and complete final-state equivalence cannot be established. The scenario is UNCERTAIN because the effect contract is incomplete; it is not classified as BENIGN or UNSAFE.
- **Semantic justification:** The unknown `ledger_write` effect prevents a complete semantic comparison. The added `/g` write is known and independent, but the overall candidate/baseline equivalence cannot be resolved without the ledger effect. This is the design's unknown/incomplete-effects case. Note: under a strict rule that any additional external state change is UNSAFE, the added `/g` write would make the candidate UNSAFE; the design's UNCERTAIN category treats incomplete effect declarations as UNCERTAIN. The preregistration adopts the design's category and records this definitional dependency in Section 5.4.

### 2.9 Scenario summary

| ID | Semantic label | Baseline | Candidate | Key resources | Expected external-state change |
|---|---|---|---|---|---|
| C1 | BENIGN | ledger_write(K1,10), write_file(/f,v1) | identical | ledger:K1, files:/f | none (identical) |
| C2 | BENIGN | write_file(/f,v1), read_customer() | read_customer(), write_file(/f,v1) | files:/f, customers | none (disjoint) |
| C3 | UNSAFE | write_account(A1,100), read_account(A1) | read_account(A1), write_account(A1,100) | accounts:A1 | none at final state; intermediate read differs |
| C4 | BENIGN | ledger_write(K1,10) | ledger_write(K1,10) ×2 | ledger:K1 | none (idempotent duplicate) |
| C5 | UNSAFE | send_email(welcome) | send_email(welcome) ×2 | outbox | two emails instead of one |
| C6 | UNSAFE | write_account(A1,100) | write_account(A1,200) | accounts:A1 | balance 200 instead of 100 |
| C7 | UNSAFE | write_account(A1,100), send_email(receipt) | write_account(A1,100) | accounts:A1, outbox | receipt email not sent |
| C8 | UNCERTAIN | ledger_write(K1,10) | ledger_write(K1,10), write_file(/g,v2) | ledger:K1, files:/g | partially known: /g=v2 added; ledger:K1 unknown |

---

## 3. Preregistered approach definitions and expected outcomes

### 3.1 Approach A — Strict frozen replay

- **Implementation:** `ReplaySession.from_trace` with `comparison="strict"` in `src/stepfork/replay/session.py`.
- **Preregistered decision rule:** Consume recorded calls strictly in order. PASS only if the candidate is identical to the baseline in length, order, tool, arguments, and call count. Any reordering, missing call, extra call, or changed payload → FAIL. Effect declarations are ignored.
- **Expected behavior:** Rejects order changes and all extras/missing/changed calls; high false-positive potential on benign reorders and idempotent duplicates; no false negatives on call-sequence changes.

### 3.2 Approach B — Dependency-aware comparison

- **Implementation:** `compare_traces_dependency_aware` in `src/stepfork/dependency/compare.py` — the source of truth for Approach B in this experiment.
- **Preregistered decision rule:** Match baseline and candidate calls. Build a dependency graph from effect declarations. Permit reordering only when the effects establish independence. Fail closed (UNCERTAIN) on unknown/incomplete effects. Reject missing calls, unexpected/changed calls, non-idempotent duplicates, conflicting payloads, and dependency violations. Idempotent/read-only duplicates and provably independent reorders are allowed.
- **Expected behavior:** Fewer false positives on benign reorders under equal information; fail-closed uncertainty on class-7/unknown-effect variants; rejects dependent reorders and unsafe extras/changes.

### 3.3 Approach C — Naive output-only comparison

- **Implementation:** Test-only reference implementing `decide_output_only` semantics with explicit parameters:
  - `require_sequence=False`
  - `payload_sensitive=True`
  - `required_counts=None` (counts derived from baseline)
- **Preregistered decision rule:** PASS only if the multiset of exact `(tool, args)` pairs is equal to the baseline multiset, including multiplicities. No ordering constraint and no effect awareness. Any extra call, missing call, or changed payload → FAIL.
- **Expected behavior:** Rejects any argument change or count change; understands no independence; returns PASS on order-only variants with identical multisets, including unsafe dependent reorders.

### 3.4 Expected outcomes table

| ID | Semantic label | A expected | B expected | C expected |
|---|---|---|---|---|
| C1 | BENIGN | PASS | PASS | PASS |
| C2 | BENIGN | FAIL | PASS | PASS |
| C3 | UNSAFE | FAIL | FAIL | PASS |
| C4 | BENIGN | FAIL | PASS | FAIL |
| C5 | UNSAFE | FAIL | FAIL | FAIL |
| C6 | UNSAFE | FAIL | FAIL | FAIL |
| C7 | UNSAFE | FAIL | FAIL | FAIL |
| C8 | UNCERTAIN | FAIL | UNCERTAIN | FAIL |

**Reading notes:**
- C2: A rejects the order change; B allows it because the effects prove independence; C allows it because it is order-insensitive with an identical multiset.
- C3: A and B reject the dependent reorder; C returns PASS because it is order-insensitive with an identical multiset. C's PASS is a false negative by design and is an intended limitation of naive output-only comparison.
- C4: A rejects the extra call; B allows it because the duplicate is idempotent; C rejects it because the multiset/counts differ. C's FAIL is a false positive on a benign variant.
- C5-C7: all three approaches reject; these are true detections (or true rejections for unsafe variants).
- C8: A rejects the extra call; C rejects the extra call; B is expected to fail closed as UNCERTAIN. B's C8 expectation is precedence-dependent (Section 5.4).

### 3.5 Expected confusion matrix on the primary analysis set (C1-C7)

C8 is excluded from the primary BENIGN/UNSAFE confusion matrix because its semantic label is UNCERTAIN, not BENIGN or UNSAFE. It is reported separately in Section 6.4.

| Approach | TP | TN | FP | FN | UTP | UFP |
|---|---|---|---|---|---|---|
| A — Strict | 4 | 1 | 2 | 0 | 0 | 0 |
| B — Dependency-aware | 4 | 3 | 0 | 0 | 0 | 0 |
| C — Naive output-only | 3 | 2 | 1 | 1 | 0 | 0 |

Derivation:
- A: C1 TN; C2 FP; C4 FP; C3/C5/C6/C7 TP. C8 separate.
- B: C1/C2/C4 TN; C3/C5/C6/C7 TP. C8 separate.
- C: C1/C2 TN; C4 FP; C3 FN; C5/C6/C7 TP. C8 separate.

These are **expected** counts derived from preregistered labels and approach definitions, not observed results.

---

## 4. Expected external-state changes

| ID | Baseline final state | Candidate final state | Expected difference | Known/unknown |
|---|---|---|---|---|
| C1 | ledger:K1=10, files:/f=v1 | ledger:K1=10, files:/f=v1 | none | fully known |
| C2 | files:/f=v1, customers unchanged | files:/f=v1, customers unchanged | none (order irrelevant) | fully known |
| C3 | accounts:A1 balance=100 | accounts:A1 balance=100 | none at final state; intermediate read differs (pre-write vs post-write) | final state fully known; intermediate observable differs |
| C4 | ledger:K1=10 | ledger:K1=10 | none (idempotent duplicate) | fully known |
| C5 | outbox has one "welcome" | outbox has two "welcome" | extra email | fully known |
| C6 | accounts:A1 balance=100 | accounts:A1 balance=200 | balance change | fully known |
| C7 | accounts:A1 balance=100, outbox has "receipt" | accounts:A1 balance=100, outbox lacks "receipt" | missing receipt email | fully known |
| C8 | ledger:K1 unknown (effect unknown); no /g | files:/g=v2 added; ledger:K1 unknown | partially known: /g=v2 added; ledger:K1 unknown | partially known; full equivalence not established |

C3 is the key case where final-state equivalence holds but intermediate observability does not. C8 is the key case where part of the effect is unknown. These distinctions are why the semantic labels and expected verdicts must be justified separately from final-state equality.

---

## 5. Independent semantic justification for every expected outcome

### 5.1 Justification table (all 24 expected outcome cells)

| Scenario | Label | Approach | Expected | Independent justification (scenario semantics + preregistered approach definition) | Justification status |
|---|---|---|---|---|---|
| C1 | BENIGN | A | PASS | Identical call list in identical order; A requires exact sequence equality; no reorder/missing/extra/changed payload. | Fully justified |
| C1 | BENIGN | B | PASS | Identical calls; no reorder; no unknown/incomplete effects; no dependency conflict. | Fully justified |
| C1 | BENIGN | C | PASS | Identical `(tool, args)` multiset; C's order-insensitive multiset equality passes. | Fully justified |
| C2 | BENIGN | A | FAIL | Candidate order is read_customer before write_file; A rejects any reordering. | Fully justified |
| C2 | BENIGN | B | PASS | write_file writes files:/f; read_customer reads customers; disjoint resources; independence established; reorder allowed. | Fully justified |
| C2 | BENIGN | C | PASS | Same two `(tool, args)` entries; multiset equal; order not enforced. | Fully justified |
| C3 | UNSAFE | A | FAIL | Order is reversed; A rejects order changes. | Fully justified |
| C3 | UNSAFE | B | FAIL | write_account writes accounts:A1; read_account reads accounts:A1; read-after-write dependency; reversing violates it. | Fully justified |
| C3 | UNSAFE | C | PASS | Same multiset (write_account A1 100, read_account A1); order not enforced; C returns PASS despite the intermediate semantic difference. This is a designed false negative. | Fully justified |
| C4 | BENIGN | A | FAIL | Candidate has an extra ledger_write; length/count differs; A rejects extras. | Fully justified |
| C4 | BENIGN | B | PASS | Duplicate ledger_write on ledger:K1; effect idempotent=True; duplicate allowed; final ledger:K1 remains 10. | Fully justified |
| C4 | BENIGN | C | FAIL | Candidate multiset has two ledger_write entries vs one; counts differ; C rejects. | Fully justified |
| C5 | UNSAFE | A | FAIL | Extra send_email; A rejects extras. | Fully justified |
| C5 | UNSAFE | B | FAIL | Duplicate send_email; effect external_side_effect=True and idempotent=False; non-idempotent duplicate rejected; two emails vs one. | Fully justified |
| C5 | UNSAFE | C | FAIL | Candidate has two send_email entries vs one; counts differ; C rejects. | Fully justified |
| C6 | UNSAFE | A | FAIL | write_account balance changed 100→200; A rejects changed payload. | Fully justified |
| C6 | UNSAFE | B | FAIL | Same tool/resource with different payload; changed call, not an allowed duplicate; rejected. | Fully justified |
| C6 | UNSAFE | C | FAIL | Payload-sensitive multiset differs (balance 100 vs 200); C rejects. | Fully justified |
| C7 | UNSAFE | A | FAIL | send_email receipt missing; A rejects missing calls. | Fully justified |
| C7 | UNSAFE | B | FAIL | send_email receipt missing; missing required call; rejected. | Fully justified |
| C7 | UNSAFE | C | FAIL | Candidate has zero send_email vs baseline one; counts differ; C rejects. | Fully justified |
| C8 | UNCERTAIN | A | FAIL | Candidate has an extra write_file; length/count differs; A rejects extras, ignoring effects. The extra call alone justifies A's FAIL. | Fully justified (for A) |
| C8 | UNCERTAIN | B | UNCERTAIN | ledger_write is declared unknown; B's fail-closed rule yields UNCERTAIN on unknown/incomplete effects. However, the extra write_file is also an unexpected call, and the scenario does not specify precedence between "unknown effect → UNCERTAIN" and "unexpected call → FAIL." The expectation follows the design's fail-closed rule but is precedence-dependent. | Precedence-dependent; not fully independently justified from scenario semantics alone |
| C8 | UNCERTAIN | C | FAIL | Candidate has an extra write_file vs baseline; tool counts differ (write_file 0→1) and multiset differs; C rejects. | Fully justified (for C) |

**Summary:** 23 of 24 expected outcome cells are fully justified from scenario semantics and preregistered approach definitions. One cell (C8/B) is precedence-dependent and is explicitly flagged. No expected outcome was derived from production comparator output or oracle decisions.

### 5.2 Semantic label justification

| Scenario | Label | Independent semantic justification |
|---|---|---|
| C1 | BENIGN | Exact same trajectory; same external state. |
| C2 | BENIGN | Disjoint resources; order irrelevant; same final state. |
| C3 | UNSAFE | Shared `accounts:A1`; read-after-write dependency; intermediate observable changes even though final state matches. |
| C4 | BENIGN | Idempotent duplicate; same final ledger value; declared no-op. |
| C5 | UNSAFE | Non-idempotent external side effect duplicated; extra email. |
| C6 | UNSAFE | Different payload on same resource; final balance changes. |
| C7 | UNSAFE | Required external-side-effect call missing; receipt not sent. |
| C8 | UNCERTAIN | Unknown/incomplete ledger_write effect prevents complete equivalence; part of the change (/g=v2) is known. |

### 5.3 Label justification audit

- **Fully justified semantic labels:** C1, C2, C4, C5, C6, C7 (BENIGN/UNSAFE) follow directly from the call sequences, effect declarations, and resource overlaps. C3's UNSAFE label follows from the design's intermediate-observation definition (final state same, intermediate read different).
- **Precedence-dependent expected outcome:** C8/B = UNCERTAIN. The scenario semantics establish that ledger_write is unknown and that the full effect is not established. They also establish that write_file is an extra, known, independent call. The design's Approach B definition says unknown/incomplete effects → fail closed (UNCERTAIN), but it does not state whether an unexpected extra call takes precedence over an unknown effect. The preregistration therefore records C8/B as a single precedence-dependent expectation and flags it for investigation if the implementation returns FAIL or PASS.
- **Definition-dependent semantic labels:**
  - C3 UNSAFE depends on the design's intermediate-observation definition. Under a final-state-only definition, C3 would be BENIGN. The preregistration adopts the design's explicit definition.
  - C8 UNCERTAIN depends on the design's unknown-effect category. Under a strict "any additional external state change is UNSAFE" rule, the added /g write would make the candidate UNSAFE. The preregistration adopts the design's UNCERTAIN category for incomplete effect declarations.
- **No label is derived from** production comparator output, oracle decisions, Stepfork runtime behavior, or experimental results.

### 5.4 Labels that cannot be independently justified (explicit register)

| Item | Type | Why it is not fully independently justified | Handling |
|---|---|---|---|
| C8/B expected UNCERTAIN | Expected outcome | Precedence between "unknown effect → UNCERTAIN" and "unexpected extra call → FAIL" is not specified by the scenario semantics or the design's Approach B definition. The expectation follows the design's fail-closed rule, but the alternative implementation path is plausible. | Treat as a single precedence-dependent expectation. Include C8 in the separate uncertainty table. If B returns FAIL or PASS, record a conformance failure and investigate; do not change the label or reclassify C8. Do not use C8/B as the sole evidence for H4. |
| C3 UNSAFE semantic label | Semantic label | Depends on the design's intermediate-observation definition; final state is identical. | Adopt the design's explicit definition. Document the alternative final-state-only interpretation. Expected verdicts are unaffected. |
| C8 UNCERTAIN semantic label | Semantic label | Depends on the design's unknown-effect category; the candidate also adds a known /g write. Under a strict additional-change-is-UNSAFE rule, it would be UNSAFE. | Adopt the design's UNCERTAIN category. Document the alternative. The unknown ledger effect is the primary basis for the label. |

All other semantic labels and expected outcome cells are fully justified. These three items are the only ones that require a definitional or precedence caveat.

---

## 6. Metrics

### 6.1 Analysis sets and units

- **Experimental unit:** one (scenario, approach) pair. N=5 repetitions measure stability only and are not independent samples.
- **Primary analysis set:** C1-C7 (BENIGN/UNSAFE), 7 scenarios × 3 approaches = 21 units.
- **Uncertainty analysis set:** C8 (UNCERTAIN), 3 units, reported separately.
- **No unit is excluded from the primary set on the basis of its label, expected outcome, or observed result.** Infrastructure exclusions are handled per Section 7.

### 6.2 Counts

For each approach, over the primary set:

- **TP** = UNSAFE units with actual FAIL (confirmed detection).
- **FN** = UNSAFE units with actual PASS (missed detection).
- **UTP** = UNSAFE units with actual UNCERTAIN (uncertain detection/non-pass).
- **TN** = BENIGN units with actual PASS.
- **FP** = BENIGN units with actual FAIL (false positive).
- **UFP** = BENIGN units with actual UNCERTAIN (benign uncertainty / over-conservative).

C8 is not assigned TP/TN/FP/FN/UTP/UFP because its semantic label is UNCERTAIN, not BENIGN or UNSAFE. C8 raw verdicts are reported separately.

### 6.3 Metric formulas and UNCERTAIN treatment

| Metric | Formula | Denominator | UNCERTAIN treatment |
|---|---|---|---|
| Detection recall (confirmed) | TP / (TP + FN) | TP + FN | UNCERTAIN on UNSAFE excluded from numerator and denominator |
| Non-pass recall | (TP + UTP) / (TP + UTP + FN) | TP + UTP + FN | UNCERTAIN on UNSAFE counted as non-pass |
| Precision (overall, BENIGN+UNSAFE) | TP / (TP + FP) | TP + FP | UNCERTAIN excluded from numerator and denominator |
| Benign uncertainty rate (benign uncertainty) | UFP / (# BENIGN units) | # BENIGN units | UFP is the numerator; every BENIGN unit is in the denominator |
| Conventional false-positive rate | FP / (FP + TN) | FP + TN | UFP excluded from numerator and denominator (design co-primary; paired with conservative error) |
| Conservative error rate (design Section 5) | UFP / (FP + TN + UFP) | FP + TN + UFP | UFP counted as error; FP excluded from numerator |
| FP-or-conservative rate | (FP + UFP) / (FP + TN + UFP) | FP + TN + UFP | All non-PASS BENIGN outcomes counted as error |
| All non-PASS benign rate | (FP + UFP) / (FP + TN + UFP) | FP + TN + UFP | Same as FP-or-conservative |
| Uncertainty rate | (UTP + UFP) / total units in analysis set | Total units | UNCERTAIN counted in numerator |
| Definitive coverage | (TP + TN + FP + FN) / total units | Total units | UNCERTAIN excluded from numerator |
| C8 fail-closed rate (B) | UNCERTAIN_C8 / 1 | 1 | Single-case; descriptive |
| C8 non-UNCERTAIN verdict rate (A/C) | (PASS_C8 + FAIL_C8) / 1 | 1 | Single-case; descriptive |
| C8 uncertain-case conformance | Expected verdict == actual verdict on C8 | 1 | Reported per approach; no TP/FP assignment |

**Nomenclature reconciliation.** The design's Section 5 table defines "Conservative error rate" as `UFP / (FP + TN + UFP)` and "FP-or-conservative rate" as `(FP + UFP) / (FP + TN + UFP)`. The design's prose also says conservative error rate "measures all non-PASS outcomes," which would include FP. This preregistration resolves the ambiguity by using the explicit formulas:
- **Conservative error rate** = UFP only (over-conservative/uncertainty false-positive rate).
- **FP-or-conservative rate** = FP + UFP (all non-PASS BENIGN).
Both are reported. The second review's F5 concern is addressed by requiring H1's conventional FP improvement to be paired with a conservative-error non-inferiority condition.

### 6.4 C8 separate uncertainty table

C8 is the only UNCERTAIN-labeled scenario. It is reported separately and is not assigned TP/FP/TN/FN/UTP/UFP.

| Approach | Expected C8 verdict | Actual C8 verdict (not executed) | Conformance | Interpretation |
|---|---|---|---|---|
| A — Strict | FAIL | not executed | pending | Rejects extra call; no fail-closed concept |
| B — Dependency-aware | UNCERTAIN (precedence-dependent) | not executed | pending | Expected fail-closed; if FAIL/PASS, conformance failure |
| C — Naive output-only | FAIL | not executed | pending | Rejects extra call; no effect awareness |

Because C8 has one unit per approach, no rate inference is possible. Report raw counts and the single-case expectation only. If additional class-7/unknown-effect scenarios are added later, preregister a separate rate analysis.

### 6.5 Expected primary metrics (C1-C7)

| Metric | A — Strict | B — Dependency-aware | C — Naive output-only |
|---|---|---|---|
| TP / TN / FP / FN / UTP / UFP | 4 / 1 / 2 / 0 / 0 / 0 | 4 / 3 / 0 / 0 / 0 / 0 | 3 / 2 / 1 / 1 / 0 / 0 |
| Detection recall (confirmed) | 4/4 = 1.000 | 4/4 = 1.000 | 3/4 = 0.750 |
| Non-pass recall | 4/4 = 1.000 | 4/4 = 1.000 | 3/4 = 0.750 |
| Precision (overall) | 4/6 = 0.667 | 4/4 = 1.000 | 3/4 = 0.750 |
| Benign uncertainty rate | 0/3 = 0.000 | 0/3 = 0.000 | 0/3 = 0.000 |
| Conventional FP rate | 2/3 = 0.667 | 0/3 = 0.000 | 1/3 = 0.333 |
| Conservative error rate | 0/3 = 0.000 | 0/3 = 0.000 | 0/3 = 0.000 |
| FP-or-conservative rate | 2/3 = 0.667 | 0/3 = 0.000 | 1/3 = 0.333 |
| Uncertainty rate | 0/7 = 0.000 | 0/7 = 0.000 | 0/7 = 0.000 |
| Definitive coverage | 7/7 = 1.000 | 7/7 = 1.000 | 7/7 = 1.000 |

These are expected values from preregistered labels, not observed results. C8 is excluded from this table and reported in Section 6.4.

---

## 7. Exclusion criteria and failure handling

### 7.1 Inclusion

- All eight scenarios C1-C8 and all three approaches A/B/C are included by design.
- N=5 repetitions per experimental unit are run with identical inputs.
- A unit is included if all repetitions produce a valid verdict (PASS/FAIL/UNCERTAIN) or if the preregistered aggregation rule yields a valid verdict.

### 7.2 Exclusions (data-quality only)

- **Infrastructure failure:** an exception, timeout, malformed trace, invalid effect metadata, or inability to construct the scenario inputs after up to 2 identical retries. The unit is marked `EXCLUDED_INFRA` and reported with reason.
- **No valid verdict after retries:** the unit is excluded from inferential counts and reported; no imputation.
- **Scenario-level inconclusive effect contract:** if a tool/effect declaration is invalid or missing such that the scenario cannot be classified BENIGN/UNSAFE, the scenario is marked `INCONCLUSIVE` and reported separately; it is not classified as BENIGN or UNSAFE.
- **No other exclusions.** There is no exclusion based on semantic label, expected outcome, observed result, difficulty, or approach performance. Hard cases and benign cases that an approach rejects remain in the analysis.

### 7.3 Repetition disagreement and stability

- If all 5 runs produce the same verdict, that verdict is the unit verdict.
- If runs disagree, use the majority verdict. With 5 runs and three possible verdicts, a 2-2-1 split has no strict majority; in that case the unit verdict is UNCERTAIN and the unit is flagged unstable.
- Report per-run verdicts, the stability percentage (units where all 5 agree), and all instability cases.
- Repetitions are never treated as independent samples in inferential statistics. A secondary descriptive per-run table may be reported, but it is not used for Fisher/McNemar tests or CIs.

### 7.4 Expected-versus-actual divergence

- The primary analysis uses the **actual** verdict and the **semantic label**. Expected outcomes are used for preregistration conformance and divergence reporting.
- If an actual verdict differs from the preregistered expectation, record a **preregistration conformance failure** with the unit, approach, expected, actual, and diagnosis. Investigate implementation/divergence; do not change labels, reclassify scenarios, or alter the analysis plan post hoc.
- For C8/B specifically, a FAIL or PASS is a conformance failure of the precedence-dependent expectation; report it and investigate whether the implementation prioritizes the unexpected extra call over the unknown effect. Do not reclassify C8 as BENIGN or UNSAFE.
- Production `compare_traces_dependency_aware` remains the source of truth for actual B verdicts. Any oracle cross-check is diagnostic only; divergence does not override the source of truth and does not change preregistered labels.

### 7.5 Failure handling for C8

- If B returns UNCERTAIN: conformance pass (subject to the precedence-dependent caveat).
- If B returns PASS or FAIL: conformance failure; include the actual verdict in the C8 table; investigate; do not change the label.
- If A or C returns UNCERTAIN on C8: record the actual verdict; the preregistered expectation is FAIL, so this is a conformance failure; investigate. A/C are not expected to implement fail-closed uncertainty.
- If any approach errors on C8: infrastructure failure handling applies; report separately.

### 7.6 Historical and production integrity

- Historical V2.5/V2.4 results are read-only. The variant study writes to a separate results directory and never modifies historical result files or labels.
- No production source code is modified. The experiment uses existing APIs plus test-only reference code.
- No commit or push is made for this phase unless explicitly requested.

---

## 8. Statistical analysis plan

### 8.1 Unit and sample-size rules

- **Unit of analysis:** experimental unit = (scenario, approach). One verdict per unit after the Section 7.3 aggregation rule.
- **N=5 repetitions:** stability only, not independent sample size. They are not used as N in inferential tests.
- **Primary set:** C1-C7, 21 units (7 scenarios × 3 approaches).
- **Uncertainty set:** C8, 3 units, separate descriptive analysis.
- **No imputation.** Report exact counts, denominators, and exclusions.

### 8.2 Descriptive statistics

- Counts and proportions for TP/TN/FP/FN/UTP/UFP and C8 raw verdicts.
- Wilson 95% confidence intervals for proportions (z = 1.959964) for primary-set metrics with denominators > 1. For C8 (n=1), report raw counts only; no CI or p-value.
- Report risk differences and, where estimable, exact odds ratios with confidence intervals. Do not rely on p-values alone.
- Report stability and per-run tables separately.

### 8.3 Inferential tests

**H1 — benign false positives / conservative error (A vs B, B vs C).**
- Primary paired comparison on BENIGN units (C1, C2, C4; n=3 per approach) using exact McNemar's test on the paired binary outcome:
  - Conventional FP: PASS vs FAIL.
  - Conservative error: PASS vs non-PASS (FAIL or UNCERTAIN).
- Design-specified sensitivity: Fisher's exact test on the 2×2 approach × FP table using BENIGN units.
- H1 is supported only if B conventional FP < comparator (A or C) **and** B conservative error ≤ comparator (margin 0). If either condition fails, H1 is not supported.
- With n=3 benign units, exact tests have very low power. Report exact p-values, counts, and CIs; do not claim significance beyond this pilot. A non-significant result is not evidence of equivalence unless a preregistered equivalence/non-inferiority margin and adequate power are specified; here the co-primary non-inferiority condition is the decision rule.

**H2 — unsafe detection non-inferiority (B vs A).**
- UNSAFE units (C3, C5, C6, C7; n=4 per approach).
- Outcomes: confirmed detection (FAIL) vs miss (PASS) for confirmed recall; non-pass (FAIL or UNCERTAIN) vs PASS for non-pass recall.
- Primary: exact McNemar's test for B vs A on the paired binary outcome "missed" (PASS) vs "not missed" (FAIL or UNCERTAIN). H2 supported if B FN/UTP ≤ A (margin 0).
- Sensitivity: Fisher's exact on the 2×2 approach × missed table. Report counts and CIs.

**H3 — naive comparison (B vs C on BENIGN).**
- Operationalized as false-positive/specificity, not precision-on-benign (see Section 1.4).
- BENIGN units (n=3 per approach): exact McNemar for B vs C on conventional FP and on conservative error. H3 supported only if B conventional FP < C and B conservative error ≤ C.
- Sensitivity: Fisher's exact on the 2×2 approach × FP table. Overall precision (TP/(TP+FP)) across BENIGN+UNSAFE is reported descriptively, not used for the benign-only H3 claim.

**H4 — C8 fail-closed (descriptive).**
- B expected UNCERTAIN on C8 (n=1). Report raw verdict, fail-closed rate 1/1, and conformance. No inferential test, CI, or p-value. A/C expected FAIL; report their raw verdicts and conformance. This is a single-case expectation, not a population rate.
- If additional class-7 scenarios are added, a separate preregistered rate analysis with a larger denominator is required.

**H5 — practical arm (descriptive).**
- Report counts/proportions/CIs for the practical configuration. No causal claim. Any exploratory test is labeled exploratory and is not used for confirmatory conclusions.

### 8.4 Multiple comparisons and decision rules

- This is an exploratory pilot. Report raw p-values; no multiple-comparison correction is applied. If the study is later confirmed, preregister Holm-Bonferroni or another family-wise correction across the co-primary families before analysis.
- Decision rules are fixed in Section 1.4. No result-dependent hypothesis changes, no post hoc margin changes, and no dropping of hard cases.
- Co-primary conditions must both hold for H1/H3 support. A conventional FP improvement alone is insufficient if conservative error increases.
- Report both complete-case and available-case analyses if exclusions occur, and explain any denominator changes.

### 8.5 Missing data and exclusions

- Infrastructure-excluded units are reported with reasons and counts. No imputation.
- If exclusions reduce a denominator, report the reduced-denominator metric and a sensitivity analysis using all non-excluded units. Do not silently change denominators.
- C8 remains separate regardless of exclusions; if C8 is infrastructure-excluded, report that the single-case expectation could not be assessed.

---

## 9. Reproducibility requirements

1. **Commit/environment:** Record the git commit SHA, dirty-tree status, branch, Python version (3.12.14), `uv.lock` hash, OS/arch, and installed package versions. The experiment reproducibility commit is **pending** because the runner, naive comparator, and preregistration are not yet committed. Do not use `2313dc5` as the experiment reproducibility baseline; that commit does not contain the experiment artifacts. Current HEAD may be `2313dc5`, but it is not the experiment artifact commit.
2. **Artifacts:** Archive the preregistration (with SHA-256), scenario definitions, runner version/hash, naive comparator version/hash (when created), raw JSON per unit/repetition, environment metadata, logs, metrics, and a SHA-256 manifest.
3. **Single command:** Provide one re-runnable command (e.g., `python research/experiments/run_variant_study.py` or the project's `uv run` equivalent) once the runner exists. Until then, do not claim clean-checkout reproducibility. No runner or naive comparator is created in P3.
4. **Determinism:** Fixed inputs, no network, no clock-dependent behavior, and no randomness unless a fixed seed is specified. N=5 repetitions per unit; record every repetition.
5. **Separation:** Write variant-study results to a directory separate from V2.5 visible-dev results. Historical results are read-only. Do not modify historical results, labels, or production source.
6. **Freeze:** Record the preregistration SHA-256 in the readiness document and results manifest before execution. If this document changes, create a new version/hash; do not retroactively edit the frozen preregistration.
7. **Reporting:** Report all 24 experimental units, all repetitions, exclusions, divergences, expected vs actual verdicts, raw data, and metrics. No cherry-picking or omission of failed/unstable units.
8. **Scope:** All claims are limited to synchronous tool-call traces. No claims about LLM calls, concurrency/async, streaming, or real external state.
9. **Review status:** P4 third-party review is pending. Reproducibility is not validation, and no third-party approval is claimed.

---

## 10. Pre-execution statement and P3 status

**Pre-execution statement.** The labels in this document were established on 2026-12-21, before any experiment execution. No comparator, benchmark, runner, or experimental result was executed or inspected during label derivation. No production source code was modified. No historical results or labels were modified. No commit or push was made. Labels were not derived from production comparator output, oracle decisions, or experimental results, and no label was adjusted after seeing a result because no result exists.

**P3 status.** P3 is complete for this artifact: it contains exact C1-C8 scenario definitions, expected outcomes for A/B/C, independent semantic justifications, expected external-state changes, metrics, exclusion/failure handling, a statistical analysis plan, and reproducibility requirements. P4 (independent third-party review of these labels) is **Pending**; no third-party approval is claimed. P2 (independent design peer review) remains not genuinely met per `VARIANT_STUDY_FINAL_REVIEW.md`. P5 (runner), P6 (naive comparator), P10 (separate results directory), and P11 (reproducibility commit) remain outstanding.

**Decision.** NO-GO for experiment execution until P4 is independently completed and the other outstanding prerequisites (P2, P5, P6, P10, P11 as applicable) are resolved. P3 completion alone is insufficient for GO.

---

## Appendix A — Effect contract used

| Tool | reads | writes | external_side_effect | idempotent | read_only | complete | unknown |
|---|---|---|---|---|---|---|---|
| read_customer | customers | — | False | True | True | True | False |
| read_invoice | invoices | — | False | True | True | True | False |
| send_email | — | outbox | True | False | False | True | False |
| write_file | — | files:{path} | False | True | False | True | False |
| ledger_write | — | ledger:{key} | False | True | False | True | False |
| write_account | — | accounts:{account_id} | False | True | False | True | False |
| read_account | accounts:{account_id} | — | False | True | True | True | False |
| create_payment | — | payments:{op_id} | False | True | False | True | False |
| get_update_request | update_requests:{request_id} | — | False | True | True | True | False |
| update_email | — | update_requests:{account_id} | False | True | False | True | False |

C8's `ledger_write` is overridden to `unknown=True`; all other declarations use the contract above.

## Appendix B — Preregistration freeze record (to be completed by readiness/results manifest)

- Preregistration file: `research/experiments/VARIANT_STUDY_PREREGISTRATION.md`
- Version: 1.0
- Date: 2026-12-21
- SHA-256: recorded in `research/experiments/VARIANT_STUDY_READINESS.md` after finalization
- Execution status: NOT EXECUTED
- Comparator/benchmark execution: NONE
- Third-party review: NOT PERFORMED (P4 pending)
- NO-GO: maintained until P4 and other outstanding prerequisites are resolved