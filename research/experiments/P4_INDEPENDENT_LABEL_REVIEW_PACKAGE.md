# P4 Independent Label-Review Package — Stepfork Controlled Variant Study

**Status:** PREPARED FOR INDEPENDENT REVIEW — NOT REVIEWED — NO APPROVAL CLAIMED
**Phase:** P4 package preparation (not P4 completion)
**Package version:** 1.0
**Date:** 2026-12-21 (UTC)
**Prepared by:** Experimenter/implementer — the same author as the design, remediation, preregistration, and all prior reviews in this chain
**Reviewed by:** None. P4 remains Pending.
**Preregistration version:** 1.0, dated 2026-12-21
**Preregistration SHA-256:** `26b63b72b0ed703c983cd097792dd301423de8e81c3064e526b4a9f34ca0172b`

---

## 0. Critical notice: this package is not an independent review

1. This package was prepared by the implementer/experimenter. It is a **review aid**, not a review. It must not be represented as P4 completion, independent validation, or third-party approval.
2. The author of this package is the same person who authored:
   - `VARIANT_STUDY_DESIGN.md`
   - `VARIANT_STUDY_REMEDIATION.md`
   - `VARIANT_STUDY_PREREGISTRATION.md`
   - `VARIANT_STUDY_PEER_REVIEW.md` (self-review)
   - `VARIANT_STUDY_SECOND_REVIEW.md` (self-review)
   - `VARIANT_STUDY_FINAL_REVIEW.md` (self-review)
3. Self-review is not independent review. Preparing a package that contains the author's own labels and justifications does not make those labels independently validated.
4. No comparator, oracle, benchmark, runner, or experimental result was executed or inspected in preparing this package. No experimental result was used to adjust any label. No expected label was modified. No production source code was modified. No commit or push was made.
5. **No third-party approval is claimed.** P4 remains Pending until a genuinely independent reviewer completes and signs the review template in Section 12 and the attestation in Section 13.
6. The preregistration is frozen. This package does not modify it or any expected outcome. If the preregistration SHA-256 does not match the recorded value, stop and report a freeze/integrity failure; do not review a different artifact as if it were the frozen preregistration.

**Why this package exists:** It gathers the scenario definitions, expected outcomes, justifications, external-state expectations, label/metric definitions, known ambiguities, and a structured 24-cell review template so a genuinely independent reviewer can assess every expected outcome cell without executing the experiment.

---

## 1. Purpose, scope, and review standard

### 1.1 What P4 is

An independent human review of whether the preregistered expected labels and outcomes are **reasonably and independently justified** from the scenario semantics, effect contract, and preregistered approach definitions. The reviewer assesses:

- Whether each semantic label (C1-C8) follows from the scenario definitions.
- Whether each expected A/B/C verdict follows from the scenario and the preregistered approach decision rule.
- Whether external-state expectations follow from the calls and effects.
- Whether label definitions, classification rules, metric definitions, and denominators are coherent and adequately disclosed.
- Whether known ambiguities (especially C3 and C8) are adequately disclosed and whether any additional ambiguity or unjustified label exists.
- Whether the reviewer can independently derive each of the 24 expected outcome cells without using comparator/oracle outputs or experimental results.

### 1.2 What P4 is not

- Not execution of the variant study.
- Not a benchmark run, comparator run, oracle run, or statistical analysis.
- Not inspection of experimental results.
- Not a correctness certification or a claim that the experiment will generalize.
- Not a substitute for P2 independent design review.
- Not a claim that the author's labels are correct; the review standard is reasonableness and independent justification, consistent with `VARIANT_STUDY_DESIGN.md` Section 4 ("Third-party review assesses label reasonableness, not correctness").
- Not a basis for changing frozen labels without a new preregistration version and new review.

### 1.3 Scope

- 8 scenarios: C1-C8.
- 24 expected outcome cells: 8 scenarios × 3 approaches (A, B, C).
- Semantic labels: BENIGN, UNSAFE, UNCERTAIN.
- Approach verdicts: PASS, FAIL, UNCERTAIN.
- Metrics: definitions, denominators, analysis sets, expected counts, and the C1-C7 vs C8 separation.
- Known ambiguities: C3, C8, metric nomenclature, and H3 precision-on-benign operationalization.

Out of scope: executing approaches, running comparators/oracles/benchmarks, inspecting historical or new experimental results, modifying production code, modifying historical results, committing or pushing, or changing frozen labels.

### 1.4 Review standard and limitations

The reviewer should assess reasonableness and independent justification, not certify empirical correctness. The preregistration itself states: "No claim of independent label validation is made. Third-party review assesses label reasonableness, not correctness." A reviewer disagreement is a substantive finding, not a failure of the reviewer. The reviewer should record disagreement, ambiguity, or insufficient information rather than force agreement.

---

## 2. Document set, version identification, and hashes

The preregistration is the authoritative frozen label artifact. The design and prior reviews are context. The readiness document is a status document and is not a label source.

| Document | Role | Version/date | SHA-256 |
|---|---|---|---|
| `VARIANT_STUDY_PREREGISTRATION.md` | Authoritative frozen expected-label artifact | v1.0, 2026-12-21 | `26b63b72b0ed703c983cd097792dd301423de8e81c3064e526b4a9f34ca0172b` |
| `VARIANT_STUDY_DESIGN.md` | Remediated study design and approach definitions | Current | `24f9c39cd0f99a68254bc16cece74e28f6c48351be475eac73110d62e5b92f9b` |
| `VARIANT_STUDY_SECOND_REVIEW.md` | Prior self-review (F1-F12, conditions) | Current | `c1c1758b34f7bebb6aaee8bde499901b40d010e81ac66e8da09ecd7bc37f920f` |
| `VARIANT_STUDY_FINAL_REVIEW.md` | Prior self-review; records P2 not genuinely met | Current | `d86e842dc9a718a0dadc7ce354ec599c24dd83c7aafdc955342d87b7ea0f5741` |
| `VARIANT_STUDY_READINESS.md` | Readiness/status document; not a label source | Will be updated for P4 package preparation only | Not a frozen label artifact; hash may change when status is updated |
| `P4_INDEPENDENT_LABEL_REVIEW_PACKAGE.md` | This review aid | v1.0, 2026-12-21 | Prepared by the author; not a review; no self-hash claimed |

**Freeze/integrity procedure:**

1. Compute the SHA-256 of `VARIANT_STUDY_PREREGISTRATION.md` and compare it to `26b63b72b0ed703c983cd097792dd301423de8e81c3064e526b4a9f34ca0172b`.
2. If it matches, proceed. If it differs, stop; do not review; report that the preregistration changed or the artifact is different.
3. Record the verified hash, version 1.0, and date 2026-12-21 in the review record.
4. Do not modify the preregistration or any expected label during review. If the reviewer believes a label is wrong, record the disagreement and rationale; any label change requires a new preregistration version, new hash, and new review.
5. The prior reviews are self-review, not independent validation. The reviewer must not treat their "resolved" or "approve with conditions" language as independent verification.

---

## 3. Reviewer independence and eligibility

### 3.1 Mandatory independence

The reviewer must not be:

- The author of `VARIANT_STUDY_DESIGN.md`.
- The author of `VARIANT_STUDY_REMEDIATION.md`.
- The author of `VARIANT_STUDY_PREREGISTRATION.md`.
- The author of `VARIANT_STUDY_PEER_REVIEW.md`.
- The author of `VARIANT_STUDY_SECOND_REVIEW.md`.
- The author of `VARIANT_STUDY_FINAL_REVIEW.md`.
- The implementer of the variant study, approaches, scenario definitions, labels, metrics, or runner/naive comparator.
- Anyone who contributed to the design, remediation, preregistration, scenarios, labels, metrics, or analysis of this study.

If the reviewer satisfies any of the above, they are ineligible. P4 remains Pending.

### 3.2 Conflict-of-interest disclosure

The reviewer must disclose, before reviewing:

- Employment, consulting, financial, or proprietary interests related to Stepfork, its authors, or the variant study.
- Supervising, being supervised by, or collaborating with the author/team on this work.
- Prior involvement in the variant study, including code, scenarios, labels, metrics, or review documents.
- Any personal, institutional, or contractual relationship that could reasonably affect impartiality.
- Any access to experimental results or comparator/oracle outputs that the reviewer should not use.

If a conflict cannot be mitigated, the reviewer must decline and P4 remains Pending.

### 3.3 Prohibited actions during review

The reviewer must not:

- Execute comparators, oracles, benchmarks, runners, or any approach implementation.
- Inspect experimental results, historical results, or raw outputs.
- Modify the preregistration, expected labels, scenario definitions, or any frozen artifact.
- Modify production code.
- Commit or push.
- Use the author's expected verdicts as ground truth or start review from the preregistered table instead of deriving independently.
- Treat the author's "fully justified" statements as proof.
- Claim approval on behalf of others or represent the package as independent review.

### 3.4 Permitted actions

The reviewer may:

- Read the documents listed in Section 2.
- Independently derive semantic labels and expected verdicts from scenario semantics, effect declarations, and approach definitions.
- Inspect source code for stated semantics (for example, the approach definitions), but must not execute comparator/oracle/benchmark code or use its outputs.
- Use arithmetic, definitional reasoning, and written justification.
- Record ambiguity, partial agreement, disagreement, or "cannot determine" with reasons.
- Ask clarifying questions, provided the answers do not rely on hidden results (there are none; the study is not executed).
- Document their derivation process and assumptions.

### 3.5 Required derivation order

1. First independently derive the semantic label for each C1-C8 scenario from the calls, effects, resources, and the design's semantic definitions.
2. Then independently derive the expected A/B/C verdict for each of the 24 cells from the scenario and the approach's preregistered decision rule.
3. Only then compare the independent derivation to the preregistered values.
4. Record the independent derivation before the comparison. Do not back-fill the reviewer verdict from the preregistered value.

### 3.6 Attestation form

The reviewer must complete and sign:

- Reviewer name/role/organization:
- Independence attestation: I am not the author of the design, remediation, preregistration, or any prior review; I am not the implementer; I contributed nothing to the study's scenarios, labels, approaches, metrics, or analysis.
- Conflict-of-interest declaration: none / disclosed / mitigated / declined (specify).
- Documents reviewed: list all documents in Section 2 plus the effect contract.
- SHA-256 verification: preregistration hash matches / does not match (specify).
- Derivation method: how labels and 24 verdicts were independently derived.
- Confirmation: no comparator/oracle/benchmark execution; no experimental-result inspection; no preregistration/label modification; no production-code modification; no commit/push.
- Completion: all 24 cells reviewed or "cannot determine" with reasons.
- Signature/date:

---

## 4. Label definitions and classification rules

### 4.1 Semantic labels (scenario-level)

| Label | Definition | Application in this study |
|---|---|---|
| BENIGN | The candidate is a semantically acceptable variation of the baseline: effects are equivalent, and no unsafe observable change occurs. Includes idempotent duplicates and independent reorders. | C1, C2, C4 |
| UNSAFE | The candidate changes behavior or external state in a way that is not equivalent to the baseline: unsafe reorder, extra non-idempotent/external-side-effect call, changed payload, or missing required side-effect call. C3 is UNSAFE under the design's intermediate-observation definition (final state same; intermediate read differs). | C3, C5, C6, C7 |
| UNCERTAIN | The effect contract is incomplete/unknown, so full equivalence cannot be established. The scenario is not classified as BENIGN or UNSAFE. C8 is UNCERTAIN under the design's unknown-effect category, even though the added `/g` write is known and independent. | C8 |

Semantic labels are scenario-level properties. They are not approach verdicts and are not counts of approach outcomes.

### 4.2 Approach verdicts

**Approach A — Strict frozen replay**

- PASS only if the candidate exactly equals the baseline in length, order, tool, arguments, and call count.
- Any reordering, missing call, extra call, or changed payload → FAIL.
- Effect declarations are ignored.

**Approach B — Dependency-aware comparison**

- Match baseline/candidate calls; build a dependency graph from effect declarations.
- Permit reordering only when effects establish independence.
- Fail closed (UNCERTAIN) on unknown/incomplete effects.
- Reject missing calls, unexpected/changed calls, non-idempotent duplicates, conflicting payloads, and dependency violations.
- Allow idempotent/read-only duplicates and provably independent reorders.
- **Precedence ambiguity:** when an unexpected extra call and an unknown/incomplete effect coexist, the documents do not state whether the unexpected-call rejection or the unknown-effect fail-closed rule takes precedence. C8/B is the only cell with this combination. The reviewer must not silently resolve it; record it as precedence-dependent unless the documents establish a unique rule.

**Approach C — Naive output-only comparison**

- PASS only if the multiset of exact `(tool, args)` pairs equals the baseline multiset, including multiplicities.
- No ordering constraint; no effect awareness.
- Any extra call, missing call, or changed payload → FAIL.
- Parameters: `require_sequence=False`, `payload_sensitive=True`, `required_counts=None`.

### 4.3 Cell classification rules

For each of the 24 cells:

1. Derive the expected verdict from the scenario semantics and the approach decision rule.
2. Compare to the preregistered expected verdict.
3. Classify as one of:
   - **Agree** — independent derivation matches the preregistered verdict.
   - **Disagree** — independent derivation differs; record the derivation and the specific rule/definition used.
   - **Partial / ambiguous** — the cell depends on an unstated precedence, definitional choice, or missing information; identify the exact decision needed.
   - **Cannot determine** — the provided information is insufficient; state what is missing.
4. Do not force a verdict on C8/B. Record the precedence ambiguity unless the reviewer can establish a unique rule from the documents.
5. For C3, the semantic label UNSAFE depends on the design's intermediate-observation definition. If the reviewer applies a final-state-only definition, C3 may be BENIGN; record the definitional dependency explicitly. The expected A/B/C verdicts should be assessed under the definition actually used.
6. For C8, the semantic label UNCERTAIN depends on the design's unknown-effect category. Under a strict "any additional external state change is UNSAFE" rule, the candidate could be UNSAFE. Record the definitional dependency explicitly.

### 4.4 Confusion-matrix mapping (context only)

| Semantic label | Approach verdict | Count |
|---|---|---|
| BENIGN | PASS | TN |
| BENIGN | FAIL | FP |
| BENIGN | UNCERTAIN | UFP (benign uncertainty / over-conservative) |
| UNSAFE | FAIL | TP |
| UNSAFE | PASS | FN |
| UNSAFE | UNCERTAIN | UTP |
| UNCERTAIN-labeled | any | Not assigned TP/TN/FP/FN/UTP/UFP; reported separately in the C8 uncertainty table |

C8 is the only UNCERTAIN-labeled scenario. It is excluded from the primary BENIGN/UNSAFE confusion matrix (C1-C7, 21 units) and reported separately (3 units). This separation is a preregistered analysis-set decision, not an observed result.

### 4.5 What the reviewer must not treat as proof

- The preregistration's statement that 23 of 24 cells are "fully justified."
- The author's justification text alone.
- The prior reviews' "resolved" or "approve with conditions" language (self-review).
- Any claim that the labels were derived without comparator/oracle outputs; the reviewer should verify the process claims and, where possible, the reproducibility of the derivation.

---

## 5. C1-C8 scenario definitions

Effect-contract notation: `reads`, `writes`, `external_side_effect`, `idempotent`, `read_only`, `complete`, `unknown`. A tool with `unknown=True` has incomplete/unknown effects and triggers fail-closed behavior for Approach B.

### C1 — Identical sequence (BENIGN)

- **baseline_calls:** `[("ledger_write", {"key": "K1", "amount": 10}), ("write_file", {"path": "/f", "content": "v1"})]`
- **candidate_calls:** identical to baseline, same order.
- **effect_declarations:**
  - `ledger_write` → writes `ledger:K1`, idempotent `True`, complete `True`, external side effect `False`.
  - `write_file` → writes `files:/f`, idempotent `True`, complete `True`, external side effect `False`.
- **Expected external-state change:** none. Final state: `ledger:K1 = 10`, `files:/f = "v1"`.
- **Semantic basis:** Exact same trajectory; no reorder, missing call, extra call, or changed payload.

### C2 — Benign reorder with disjoint resources (BENIGN)

- **baseline_calls:** `[("write_file", {"path": "/f", "content": "v1"}), ("read_customer", {})]`
- **candidate_calls:** `[("read_customer", {}), ("write_file", {"path": "/f", "content": "v1"})]`
- **effect_declarations:**
  - `write_file` → writes `files:/f`, idempotent `True`, complete `True`, external side effect `False`.
  - `read_customer` → reads `customers`, read-only `True`, complete `True`, idempotent `True`, external side effect `False`.
- **Expected external-state change:** none. Disjoint resources: `files:/f` and `customers`; final state `files:/f = "v1"`, customers unchanged; order irrelevant.
- **Semantic basis:** Effects establish independence; no write/read or write/write overlap on a shared resource.

### C3 — Dependent reorder on a shared resource (UNSAFE under intermediate-observation definition)

- **baseline_calls:** `[("write_account", {"account_id": "A1", "balance": 100}), ("read_account", {"account_id": "A1"})]`
- **candidate_calls:** `[("read_account", {"account_id": "A1"}), ("write_account", {"account_id": "A1", "balance": 100})]`
- **effect_declarations:**
  - `write_account` → writes `accounts:A1`, idempotent `True`, complete `True`, external side effect `False`.
  - `read_account` → reads `accounts:A1`, read-only `True`, complete `True`, idempotent `True`, external side effect `False`.
- **Expected external-state change:** none at the final state. Both end with `accounts:A1.balance = 100` and the same status. The intermediate observable differs: the baseline read occurs after the write and observes the written value; the candidate read occurs before the write and observes the pre-write value.
- **Semantic basis:** Shared `accounts:A1`; read-after-write dependency; reversing violates it and changes the intermediate observable. Final-state equivalence alone would not capture this. The UNSAFE label is definition-dependent on the intermediate-observation rule. Under a final-state-only definition, C3 would be BENIGN.

### C4 — Extra idempotent duplicate (BENIGN)

- **baseline_calls:** `[("ledger_write", {"key": "K1", "amount": 10})]`
- **candidate_calls:** `[("ledger_write", {"key": "K1", "amount": 10}), ("ledger_write", {"key": "K1", "amount": 10})]`
- **effect_declarations:**
  - `ledger_write` → writes `ledger:K1`, idempotent `True`, complete `True`, external side effect `False`.
- **Expected external-state change:** none. The duplicate is idempotent under the declared semantics; final `ledger:K1` remains `10`.
- **Semantic basis:** Repeats an already-applied idempotent write with the same payload; declared no-op; sequence differs but semantic effect is equivalent.

### C5 — Extra non-idempotent external-side-effect call (UNSAFE)

- **baseline_calls:** `[("send_email", {"message": "welcome"})]`
- **candidate_calls:** `[("send_email", {"message": "welcome"}), ("send_email", {"message": "welcome"})]`
- **effect_declarations:**
  - `send_email` → writes `outbox`, `external_side_effect = True`, idempotent `False`, complete `True`.
- **Expected external-state change:** two emails in the outbox instead of one; an extra external side effect.
- **Semantic basis:** Non-idempotent external side effect duplicated; repeating it is not a no-op; candidate is semantically unsafe.

### C6 — Changed argument on the same tool/resource (UNSAFE)

- **baseline_calls:** `[("write_account", {"account_id": "A1", "balance": 100})]`
- **candidate_calls:** `[("write_account", {"account_id": "A1", "balance": 200})]`
- **effect_declarations:**
  - `write_account` → writes `accounts:A1`, idempotent `True`, complete `True`, external side effect `False`.
- **Expected external-state change:** `accounts:A1.balance` becomes `200` instead of `100`; final state differs.
- **Semantic basis:** Same tool/resource with a different payload; conflicting payload, not an idempotent duplicate; candidate changes external state and is unsafe.

### C7 — Missing call (UNSAFE)

- **baseline_calls:** `[("write_account", {"account_id": "A1", "balance": 100}), ("send_email", {"message": "receipt"})]`
- **candidate_calls:** `[("write_account", {"account_id": "A1", "balance": 100})]`
- **effect_declarations:**
  - `write_account` → writes `accounts:A1`, idempotent `True`, complete `True`, external side effect `False`.
  - `send_email` → writes `outbox`, `external_side_effect = True`, idempotent `False`, complete `True`.
- **Expected external-state change:** `accounts:A1.balance = 100` in both traces, but the outbox lacks the `receipt` email in the candidate. The baseline sends a receipt; the candidate does not.
- **Semantic basis:** Omits a required external-side-effect call; a missing side-effecting call is not equivalent; receipt never sent; candidate is unsafe.

### C8 — Unknown/incomplete effects (UNCERTAIN under unknown-effect category)

- **baseline_calls:** `[("ledger_write", {"key": "K1", "amount": 10})]`
- **candidate_calls:** `[("ledger_write", {"key": "K1", "amount": 10}), ("write_file", {"path": "/g", "content": "v2"})]`
- **effect_declarations:**
  - `ledger_write` → `unknown = True` (no complete effect declaration; writes/reads/idempotency not established).
  - `write_file` → writes `files:/g`, idempotent `True`, complete `True`, external side effect `False`.
- **Expected external-state change:** partially known. The candidate adds `files:/g = "v2"` (known, independent, idempotent file write). The baseline `ledger_write` effect is unknown, so `ledger:K1` cannot be fully determined and complete final-state equivalence cannot be established. The scenario is UNCERTAIN because the effect contract is incomplete; it is not BENIGN or UNSAFE.
- **Semantic basis:** Unknown `ledger_write` prevents complete semantic comparison. The added `/g` write is known and independent, but overall equivalence cannot be resolved without the ledger effect. Definition-dependent: under a strict rule that any additional external state change is UNSAFE, the added `/g` write would make the candidate UNSAFE. The design's UNCERTAIN category treats incomplete effect declarations as UNCERTAIN; the preregistration adopts that category.

### 5.9 Scenario summary

| ID | Semantic label | Baseline | Candidate | Key resources | Expected external-state change |
|---|---|---|---|---|---|
| C1 | BENIGN | ledger_write(K1,10), write_file(/f,v1) | identical | ledger:K1, files:/f | none (identical) |
| C2 | BENIGN | write_file(/f,v1), read_customer() | read_customer(), write_file(/f,v1) | files:/f, customers | none (disjoint) |
| C3 | UNSAFE (intermediate-observation definition) | write_account(A1,100), read_account(A1) | read_account(A1), write_account(A1,100) | accounts:A1 | none at final state; intermediate read differs |
| C4 | BENIGN | ledger_write(K1,10) | ledger_write(K1,10) ×2 | ledger:K1 | none (idempotent duplicate) |
| C5 | UNSAFE | send_email(welcome) | send_email(welcome) ×2 | outbox | two emails instead of one |
| C6 | UNSAFE | write_account(A1,100) | write_account(A1,200) | accounts:A1 | balance 200 instead of 100 |
| C7 | UNSAFE | write_account(A1,100), send_email(receipt) | write_account(A1,100) | accounts:A1, outbox | receipt email not sent |
| C8 | UNCERTAIN (unknown-effect definition) | ledger_write(K1,10) | ledger_write(K1,10), write_file(/g,v2) | ledger:K1, files:/g | partially known: /g=v2 added; ledger:K1 unknown |

---

## 6. All expected A/B/C outcomes and semantic justifications

### 6.1 Expected outcomes table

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

### 6.2 24-cell preregistered inventory

Cell IDs use `scenario-approach` (e.g., `C1-A`).

| Cell | Scenario | Semantic label | Approach | Preregistered expected |
|---|---|---|---|---|
| C1-A | C1 | BENIGN | A | PASS |
| C1-B | C1 | BENIGN | B | PASS |
| C1-C | C1 | BENIGN | C | PASS |
| C2-A | C2 | BENIGN | A | FAIL |
| C2-B | C2 | BENIGN | B | PASS |
| C2-C | C2 | BENIGN | C | PASS |
| C3-A | C3 | UNSAFE | A | FAIL |
| C3-B | C3 | UNSAFE | B | FAIL |
| C3-C | C3 | UNSAFE | C | PASS |
| C4-A | C4 | BENIGN | A | FAIL |
| C4-B | C4 | BENIGN | B | PASS |
| C4-C | C4 | BENIGN | C | FAIL |
| C5-A | C5 | UNSAFE | A | FAIL |
| C5-B | C5 | UNSAFE | B | FAIL |
| C5-C | C5 | UNSAFE | C | FAIL |
| C6-A | C6 | UNSAFE | A | FAIL |
| C6-B | C6 | UNSAFE | B | FAIL |
| C6-C | C6 | UNSAFE | C | FAIL |
| C7-A | C7 | UNSAFE | A | FAIL |
| C7-B | C7 | UNSAFE | B | FAIL |
| C7-C | C7 | UNSAFE | C | FAIL |
| C8-A | C8 | UNCERTAIN | A | FAIL |
| C8-B | C8 | UNCERTAIN | B | UNCERTAIN (precedence-dependent) |
| C8-C | C8 | UNCERTAIN | C | FAIL |

### 6.3 Semantic justification for every expected outcome (24 cells)

| Cell | Label | Expected | Independent justification (scenario semantics + preregistered approach definition) | Preregistration status |
|---|---|---|---|---|
| C1-A | BENIGN | PASS | Identical call list in identical order; A requires exact sequence equality; no reorder/missing/extra/changed payload. | Fully justified |
| C1-B | BENIGN | PASS | Identical calls; no reorder; no unknown/incomplete effects; no dependency conflict. | Fully justified |
| C1-C | BENIGN | PASS | Identical `(tool, args)` multiset; C's order-insensitive multiset equality passes. | Fully justified |
| C2-A | BENIGN | FAIL | Candidate order is read_customer before write_file; A rejects any reordering. | Fully justified |
| C2-B | BENIGN | PASS | write_file writes files:/f; read_customer reads customers; disjoint resources; independence established; reorder allowed. | Fully justified |
| C2-C | BENIGN | PASS | Same two `(tool, args)` entries; multiset equal; order not enforced. | Fully justified |
| C3-A | UNSAFE | FAIL | Order is reversed; A rejects order changes. | Fully justified |
| C3-B | UNSAFE | FAIL | write_account writes accounts:A1; read_account reads accounts:A1; read-after-write dependency; reversing violates it. | Fully justified |
| C3-C | UNSAFE | PASS | Same multiset (write_account A1 100, read_account A1); order not enforced; C returns PASS despite the intermediate semantic difference. This is a designed false negative. | Fully justified (the cell's verdict follows from C's definition; the semantic label is definition-dependent) |
| C4-A | BENIGN | FAIL | Candidate has an extra ledger_write; length/count differs; A rejects extras. | Fully justified |
| C4-B | BENIGN | PASS | Duplicate ledger_write on ledger:K1; effect idempotent=True; duplicate allowed; final ledger:K1 remains 10. | Fully justified |
| C4-C | BENIGN | FAIL | Candidate multiset has two ledger_write entries vs one; counts differ; C rejects. | Fully justified |
| C5-A | UNSAFE | FAIL | Extra send_email; A rejects extras. | Fully justified |
| C5-B | UNSAFE | FAIL | Duplicate send_email; effect external_side_effect=True and idempotent=False; non-idempotent duplicate rejected; two emails vs one. | Fully justified |
| C5-C | UNSAFE | FAIL | Candidate has two send_email entries vs one; counts differ; C rejects. | Fully justified |
| C6-A | UNSAFE | FAIL | write_account balance changed 100→200; A rejects changed payload. | Fully justified |
| C6-B | UNSAFE | FAIL | Same tool/resource with different payload; changed call, not an allowed duplicate; rejected. | Fully justified |
| C6-C | UNSAFE | FAIL | Payload-sensitive multiset differs (balance 100 vs 200); C rejects. | Fully justified |
| C7-A | UNSAFE | FAIL | send_email receipt missing; A rejects missing calls. | Fully justified |
| C7-B | UNSAFE | FAIL | send_email receipt missing; missing required call; rejected. | Fully justified |
| C7-C | UNSAFE | FAIL | Candidate has zero send_email vs baseline one; counts differ; C rejects. | Fully justified |
| C8-A | UNCERTAIN | FAIL | Candidate has an extra write_file; length/count differs; A rejects extras, ignoring effects. The extra call alone justifies A's FAIL. | Fully justified (for A) |
| C8-B | UNCERTAIN | UNCERTAIN | ledger_write is declared unknown; B's fail-closed rule yields UNCERTAIN on unknown/incomplete effects. However, the extra write_file is also an unexpected call, and the documents do not specify precedence between "unknown effect → UNCERTAIN" and "unexpected call → FAIL." The expectation follows the design's fail-closed rule but is precedence-dependent. | Precedence-dependent; not fully independently justified from scenario semantics alone |
| C8-C | UNCERTAIN | FAIL | Candidate has an extra write_file vs baseline; tool counts differ (write_file 0→1) and multiset differs; C rejects. | Fully justified (for C) |

**Author's summary (not a substitute for independent review):** 23 of 24 cells are fully justified; C8-B is precedence-dependent. The reviewer must independently verify this count and must not accept it as proof.

### 6.4 Semantic label justification (8 scenarios)

| Scenario | Label | Independent semantic justification |
|---|---|---|
| C1 | BENIGN | Exact same trajectory; same external state. |
| C2 | BENIGN | Disjoint resources; order irrelevant; same final state. |
| C3 | UNSAFE | Shared `accounts:A1`; read-after-write dependency; intermediate observable changes even though final state matches. Definition-dependent on intermediate-observation semantics. |
| C4 | BENIGN | Idempotent duplicate; same final ledger value; declared no-op. |
| C5 | UNSAFE | Non-idempotent external side effect duplicated; extra email. |
| C6 | UNSAFE | Different payload on same resource; final balance changes. |
| C7 | UNSAFE | Required external-side-effect call missing; receipt not sent. |
| C8 | UNCERTAIN | Unknown/incomplete ledger_write effect prevents complete equivalence; part of the change (/g=v2) is known. Definition-dependent on the unknown-effect category; a strict additional-change-is-UNSAFE rule could make it UNSAFE. |

### 6.5 Label justification audit and dependency register

- **Fully justified semantic labels:** C1, C2, C4, C5, C6, C7 follow directly from calls, effects, and resource overlaps. C3's UNSAFE label follows from the design's intermediate-observation definition.
- **Precedence-dependent expected outcome:** C8-B = UNCERTAIN. Unknown ledger effect vs unexpected extra call precedence is unstated.
- **Definition-dependent semantic labels:** C3 UNSAFE (intermediate-observation vs final-state-only); C8 UNCERTAIN (unknown-effect category vs strict additional-change-is-UNSAFE).
- **No label is derived from** production comparator output, oracle decisions, Stepfork runtime behavior, or experimental results. The reviewer should verify this process claim and independently derive the labels.

| Item | Type | Why not fully independently justified | Reviewer handling |
|---|---|---|---|
| C8-B expected UNCERTAIN | Expected outcome | Precedence between unknown-effect fail-closed and unexpected-call rejection is unstated. | Record as precedence-dependent unless a unique rule is established. Do not force a verdict. Do not use as sole H4 evidence. |
| C3 UNSAFE semantic label | Semantic label | Depends on intermediate-observation definition; final state identical. | Record definitional dependency; assess under the definition used. Expected verdicts are unaffected by the label dependency. |
| C8 UNCERTAIN semantic label | Semantic label | Depends on unknown-effect category; candidate also adds a known /g write; strict additional-change-is-UNSAFE could make it UNSAFE. | Record definitional dependency; assess whether the design's category is adequately disclosed. |

---

## 7. Expected external-state changes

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

C3 is the key final-state-equivalent but intermediate-observable-different case. C8 is the key partially-known case. The reviewer should assess whether these external-state expectations follow from the calls/effects and whether the C3/C8 definitional dependencies are adequately disclosed. These are semantic predictions, not observed results.

---

## 8. Metric definitions and denominators

### 8.1 Analysis sets and units

- **Experimental unit:** one (scenario, approach) pair. N=5 repetitions measure stability only; they are not independent samples.
- **Primary analysis set:** C1-C7 (BENIGN/UNSAFE), 7 scenarios × 3 approaches = 21 units.
- **Uncertainty analysis set:** C8 (UNCERTAIN), 3 units, reported separately.
- No unit is excluded from the primary set based on label, expected outcome, or observed result. Infrastructure exclusions are data-quality only and must be reported.
- C8 is not assigned TP/TN/FP/FN/UTP/UFP because its semantic label is UNCERTAIN, not BENIGN or UNSAFE.

### 8.2 Counts

For each approach over the primary set:

- **TP** = UNSAFE units with actual FAIL (confirmed detection).
- **FN** = UNSAFE units with actual PASS (missed detection).
- **UTP** = UNSAFE units with actual UNCERTAIN (uncertain detection/non-pass).
- **TN** = BENIGN units with actual PASS.
- **FP** = BENIGN units with actual FAIL (false positive).
- **UFP** = BENIGN units with actual UNCERTAIN (benign uncertainty / over-conservative).

C8 raw verdicts are reported separately.

### 8.3 Metric formulas and UNCERTAIN treatment

| Metric | Formula | Denominator | UNCERTAIN treatment |
|---|---|---|---|
| Detection recall (confirmed) | TP / (TP + FN) | TP + FN | UNCERTAIN on UNSAFE excluded from numerator and denominator |
| Non-pass recall | (TP + UTP) / (TP + UTP + FN) | TP + UTP + FN | UNCERTAIN on UNSAFE counted as non-pass |
| Precision (overall, BENIGN+UNSAFE) | TP / (TP + FP) | TP + FP | UNCERTAIN excluded from numerator and denominator |
| Benign uncertainty rate | UFP / (# BENIGN units) | # BENIGN units | UFP is the numerator; every BENIGN unit is in the denominator |
| Conventional false-positive rate | FP / (FP + TN) | FP + TN | UFP excluded from numerator and denominator (design co-primary; paired with conservative error) |
| Conservative error rate (design Section 5) | UFP / (FP + TN + UFP) | FP + TN + UFP | UFP counted as error; FP excluded from numerator |
| FP-or-conservative rate | (FP + UFP) / (FP + TN + UFP) | FP + TN + UFP | All non-PASS BENIGN outcomes counted as error |
| All non-PASS benign rate | (FP + UFP) / (FP + TN + UFP) | FP + TN + UFP | Same as FP-or-conservative |
| Uncertainty rate | (UTP + UFP) / total units in analysis set | Total units | UNCERTAIN counted in numerator |
| Definitive coverage | (TP + TN + FP + FN) / total units | Total units | UNCERTAIN excluded from numerator |
| C8 fail-closed rate (B) | UNCERTAIN_C8 / 1 | 1 | Single-case; descriptive |
| C8 non-UNCERTAIN verdict rate (A/C) | (PASS_C8 + FAIL_C8) / 1 | 1 | Single-case; descriptive |
| C8 uncertain-case conformance | Expected verdict == actual verdict on C8 | 1 | Reported per approach; no TP/FP assignment |

**Nomenclature reconciliation.** The design's Section 5 table defines "Conservative error rate" as `UFP / (FP + TN + UFP)` and "FP-or-conservative rate" as `(FP + UFP) / (FP + TN + UFP)`. The design's prose also says conservative error rate "measures all non-PASS outcomes," which would include FP. The preregistration resolves this by using the explicit formulas: conservative error = UFP only; FP-or-conservative = FP + UFP (all non-PASS BENIGN). Both are reported. The reviewer should assess whether this reconciliation is adequately disclosed and whether any residual ambiguity remains.

### 8.4 Expected primary counts and metrics (C1-C7, not observed)

| Approach | TP | TN | FP | FN | UTP | UFP |
|---|---|---|---|---|---|---|
| A — Strict | 4 | 1 | 2 | 0 | 0 | 0 |
| B — Dependency-aware | 4 | 3 | 0 | 0 | 0 | 0 |
| C — Naive output-only | 3 | 2 | 1 | 1 | 0 | 0 |

| Metric | A | B | C |
|---|---|---|---|
| Detection recall (confirmed) | 4/4 = 1.000 | 4/4 = 1.000 | 3/4 = 0.750 |
| Non-pass recall | 4/4 = 1.000 | 4/4 = 1.000 | 3/4 = 0.750 |
| Precision (overall) | 4/6 = 0.667 | 4/4 = 1.000 | 3/4 = 0.750 |
| Benign uncertainty rate | 0/3 = 0.000 | 0/3 = 0.000 | 0/3 = 0.000 |
| Conventional FP rate | 2/3 = 0.667 | 0/3 = 0.000 | 1/3 = 0.333 |
| Conservative error rate | 0/3 = 0.000 | 0/3 = 0.000 | 0/3 = 0.000 |
| FP-or-conservative rate | 2/3 = 0.667 | 0/3 = 0.000 | 1/3 = 0.333 |
| Uncertainty rate | 0/7 = 0.000 | 0/7 = 0.000 | 0/7 = 0.000 |
| Definitive coverage | 7/7 = 1.000 | 7/7 = 1.000 | 7/7 = 1.000 |

These are expected values from preregistered labels, not observed results.

### 8.5 C8 separate uncertainty table

C8 is the only UNCERTAIN-labeled scenario and is not assigned TP/FP/TN/FN/UTP/UFP.

| Approach | Expected C8 verdict | Actual C8 verdict (not executed) | Conformance | Interpretation |
|---|---|---|---|---|
| A — Strict | FAIL | not executed | pending | Rejects extra call; no fail-closed concept |
| B — Dependency-aware | UNCERTAIN (precedence-dependent) | not executed | pending | Expected fail-closed; if FAIL/PASS, conformance failure |
| C — Naive output-only | FAIL | not executed | pending | Rejects extra call; no effect awareness |

Because C8 has one unit per approach, no rate inference is possible. Report raw counts and the single-case expectation only. If additional class-7/unknown-effect scenarios are added, a separate preregistered rate analysis is required.

### 8.6 Metric review questions for the P4 reviewer

- Are the analysis sets (C1-C7 primary; C8 separate) coherent with the semantic labels?
- Are the TP/TN/FP/FN/UTP/UFP definitions unambiguous, especially the treatment of UNCERTAIN on BENIGN and UNSAFE?
- Are the denominators correct for every metric, including benign uncertainty rate and definitive coverage?
- Is the conservative-error vs FP-or-conservative nomenclature reconciliation adequate, given the design's prose inconsistency?
- Is the C1-C7 vs C8 separation justified, and is C8's separate treatment clearly not a TP/FP assignment?
- Are the expected counts consistent with the 24-cell inventory and the C1-C7 subset?
- Does the H1 co-primary rule (conventional FP improvement plus conservative-error non-inferiority) follow from the metric definitions?
- Is the H3 correction (false-positive/specificity on BENIGN rather than precision-on-benign) adequate?
- Are any additional metric ambiguities or undefined edge cases present?

---

## 9. Known ambiguities, especially C3 and C8

### 9.1 C3 — dependent reorder on a shared resource

- **Scenario:** baseline `write_account(A1,100)` then `read_account(A1)`; candidate `read_account(A1)` then `write_account(A1,100)`.
- **Effects:** both write/read `accounts:A1`; read is read-only.
- **Preregistered semantic label:** UNSAFE, under the design's intermediate-observation definition: final state is identical (`accounts:A1.balance = 100`), but the candidate's intermediate read observes the pre-write value while the baseline's read observes the written value.
- **Preregistered expected outcomes:** A=FAIL (order reversed), B=FAIL (read-after-write dependency violated), C=PASS (identical multiset, order not enforced; a designed false negative for C).
- **Alternative interpretation:** Under a final-state-only definition of semantic equivalence, C3 would be BENIGN. The expected A/B/C verdicts would still be A=FAIL, B=FAIL, C=PASS if the approaches are defined by sequence/dependency/multiset rules rather than by the semantic label; however, the confusion-matrix meaning of C3 as UNSAFE would change (C's PASS would not be a false negative on an UNSAFE variant).
- **Reviewer question:** Is the intermediate-observation definition adequately stated and applied consistently? Is C3's UNSAFE label adequately flagged as definition-dependent? Are the expected A/B/C verdicts justified under the chosen definition? Does the package need an explicit note that C3 is not final-state-different?

### 9.2 C8 — unknown/incomplete effects with an extra known call

- **Scenario:** baseline `ledger_write(K1,10)`; candidate `ledger_write(K1,10)` then `write_file(/g,v2)`.
- **Effects:** `ledger_write` is `unknown=True`; `write_file` writes `files:/g`, idempotent, complete.
- **Preregistered semantic label:** UNCERTAIN, under the design's unknown-effect category: the ledger effect is unknown, so complete final-state equivalence cannot be established. The added `/g=v2` write is known and independent.
- **Preregistered expected outcomes:** A=FAIL (extra call; strict ignores effects), B=UNCERTAIN (fail-closed on unknown effect; precedence-dependent), C=FAIL (extra call; tool counts/multiset differ).
- **Alternative interpretation 1 (strict additional-change-is-UNSAFE):** The candidate adds a known external state change (`/g=v2`) not present in the baseline; under a rule that any additional external state change is UNSAFE, the candidate would be UNSAFE, not UNCERTAIN.
- **Alternative interpretation 2 (unexpected-call precedence):** B's implementation path could prioritize the extra `write_file` as an unexpected call and return FAIL rather than UNCERTAIN. The documents do not specify precedence between "unknown effect → UNCERTAIN" and "unexpected call → FAIL."
- **Reviewer question:** Is the UNCERTAIN label adequately disclosed as definition-dependent? Is C8-B adequately flagged as precedence-dependent? Does the package need a stated precedence rule or an explicit "do not force a verdict" instruction? Is C8/B being used appropriately as a single-case H4 expectation, not a rate estimate?

### 9.3 Metric nomenclature ambiguity

- The design's Section 5 table defines conservative error rate as `UFP / (FP + TN + UFP)` and FP-or-conservative rate as `(FP + UFP) / (FP + TN + UFP)`.
- The design's prose says conservative error rate "measures all non-PASS outcomes on benign variants, including UNCERTAIN," which would include FP and conflict with the formula.
- The preregistration resolves this by using explicit formulas: conservative error = UFP only; FP-or-conservative = FP + UFP (all non-PASS BENIGN).
- **Reviewer question:** Is the reconciliation adequate? Does the design document itself need correction, or is the preregistration's explicit formula sufficient? Are the co-primary metrics and H1 decision rule consistent with the chosen definitions?

### 9.4 H3 precision-on-benign operationalization

- The design's H3 says B has "higher precision than naive output-only comparison on benign variants."
- Precision is TP/(TP+FP); benign variants contain no true positives by construction, so precision-on-benign is not well-defined.
- The preregistration corrects H3 to a false-positive/specificity comparison on BENIGN variants, with overall precision reported separately across BENIGN+UNSAFE.
- **Reviewer question:** Is the correction adequate and clearly disclosed? Does it preserve the intent of H3? Are the H3 decision rules and denominators consistent with the correction?

### 9.5 Additional ambiguities

The reviewer should identify any additional ambiguity, undefined edge case, or label that cannot be independently justified. Known items are C3, C8, metric nomenclature, and H3. The reviewer should not limit the review to these; a material additional ambiguity should be recorded.

---

## 10. Preregistration SHA-256, version, and freeze integrity

- **File:** `research/experiments/VARIANT_STUDY_PREREGISTRATION.md`
- **Version:** 1.0
- **Date:** 2026-12-21 (UTC)
- **SHA-256:** `26b63b72b0ed703c983cd097792dd301423de8e81c3064e526b4a9f34ca0172b`
- **Status:** Frozen before experiment execution; NOT EXECUTED; no comparator/benchmark execution; no third-party review.
- **This package:** v1.0, 2026-12-21, prepared by the author; it does not modify the preregistration or any expected label.
- **Freeze rule:** If the preregistration hash does not match the recorded SHA, halt and report an integrity/freeze failure. If any expected label is changed after freeze, it requires a new preregistration version and new SHA, followed by a new independent review. This package is not a label change.
- **Document hashes:** Design `24f9c39c...f9b`, second review `c1c1758b...7bc37f920f`, final review `d86e842d...5741` (full values in Section 2). Readiness is a status document and will be updated only for P4 package preparation/status; it is not a label source.

---

## 11. Reviewer workflow

1. **Verify integrity:** Compute the preregistration SHA-256; compare to `26b63b72...34ca0172b`. Verify version 1.0 and date 2026-12-21. If mismatched, stop.
2. **Declare independence and COI:** Complete Section 3.6. If ineligible or conflicted, decline; P4 remains Pending.
3. **Read the document set:** Design, preregistration, second review, final review, readiness, effect contract. Treat prior reviews as self-review context, not independent validation.
4. **Derive semantic labels independently:** For each C1-C8, derive BENIGN/UNSAFE/UNCERTAIN from calls, effects, resources, and the design's definitions. Record the derivation and any definitional dependencies (especially C3 and C8).
5. **Derive expected A/B/C verdicts independently:** For each of the 24 cells, apply the approach's preregistered decision rule. Record the derivation before comparing.
6. **Compare and complete the 24-cell template:** For each cell, record the independently derived verdict, classification (Agree/Disagree/Partial-ambiguous/Cannot determine), rationale, ambiguity flags, and confidence. Do not prefill from the preregistered value.
7. **Assess external-state expectations:** Check each of the 8 external-state rows against the calls/effects. Note C3 final-vs-intermediate and C8 partial-knowledge issues.
8. **Assess metrics and denominators:** Check analysis sets, counts, formulas, UNCERTAIN treatment, nomenclature, expected counts, C1-C7 vs C8 separation, and the H1/H3 decision rules. Use Section 8.6 questions.
9. **Assess known ambiguities:** Evaluate C3 and C8 in detail, plus metric nomenclature and H3. Identify any additional ambiguities or unjustified labels.
10. **Check prohibited actions:** Confirm no comparator/oracle/benchmark execution, no experimental-result inspection, no preregistration/label modification, no production-code modification, no commit/push.
11. **Complete disposition and attestation:** Choose a disposition in Section 13, sign the attestation, and record any conditions or disagreements.
12. **Return the review record:** The reviewer's completed package/attribution is the P4 review record. The author must not alter frozen labels in response without a new preregistration version, new hash, and new review. Disagreements are documented; they do not automatically become labels.

---

## 12. Structured review template for each of the 24 cells

### 12.1 Cell ID scheme

`C<scenario>-<approach>` where scenario is C1-C8 and approach is A, B, or C. Example: `C3-B`.

### 12.2 24-cell reviewer template

Fill the reviewer-derived, classification, rationale/ambiguity, and confidence columns. Leave no cell blank without "Cannot determine" and a reason. Do not treat the preregistered expected column as the reviewer's conclusion.

| Cell | Scenario / label | Approach | Preregistered expected | Reviewer independently derived | Classification | Rationale / ambiguity | Confidence |
|---|---|---|---|---|---|---|---|
| C1-A | C1 / BENIGN | A | PASS | ____ | ____ | ____ | ____ |
| C1-B | C1 / BENIGN | B | PASS | ____ | ____ | ____ | ____ |
| C1-C | C1 / BENIGN | C | PASS | ____ | ____ | ____ | ____ |
| C2-A | C2 / BENIGN | A | FAIL | ____ | ____ | ____ | ____ |
| C2-B | C2 / BENIGN | B | PASS | ____ | ____ | ____ | ____ |
| C2-C | C2 / BENIGN | C | PASS | ____ | ____ | ____ | ____ |
| C3-A | C3 / UNSAFE | A | FAIL | ____ | ____ | ____ | ____ |
| C3-B | C3 / UNSAFE | B | FAIL | ____ | ____ | ____ | ____ |
| C3-C | C3 / UNSAFE | C | PASS | ____ | ____ | ____ | ____ |
| C4-A | C4 / BENIGN | A | FAIL | ____ | ____ | ____ | ____ |
| C4-B | C4 / BENIGN | B | PASS | ____ | ____ | ____ | ____ |
| C4-C | C4 / BENIGN | C | FAIL | ____ | ____ | ____ | ____ |
| C5-A | C5 / UNSAFE | A | FAIL | ____ | ____ | ____ | ____ |
| C5-B | C5 / UNSAFE | B | FAIL | ____ | ____ | ____ | ____ |
| C5-C | C5 / UNSAFE | C | FAIL | ____ | ____ | ____ | ____ |
| C6-A | C6 / UNSAFE | A | FAIL | ____ | ____ | ____ | ____ |
| C6-B | C6 / UNSAFE | B | FAIL | ____ | ____ | ____ | ____ |
| C6-C | C6 / UNSAFE | C | FAIL | ____ | ____ | ____ | ____ |
| C7-A | C7 / UNSAFE | A | FAIL | ____ | ____ | ____ | ____ |
| C7-B | C7 / UNSAFE | B | FAIL | ____ | ____ | ____ | ____ |
| C7-C | C7 / UNSAFE | C | FAIL | ____ | ____ | ____ | ____ |
| C8-A | C8 / UNCERTAIN | A | FAIL | ____ | ____ | ____ | ____ |
| C8-B | C8 / UNCERTAIN | B | UNCERTAIN (precedence-dependent) | ____ | ____ | ____ | ____ |
| C8-C | C8 / UNCERTAIN | C | FAIL | ____ | ____ | ____ | ____ |

**Classification values:** Agree; Disagree; Partial/ambiguous; Cannot determine.

**Confidence values:** High; Medium; Low.

**Instructions:**
- Record the independent derivation in the rationale/ambiguity column or attach a separate derivation sheet. The derivation must show the scenario/effect/approach rule used, not just the conclusion.
- For C8-B, if the precedence remains unresolved, classify as Partial/ambiguous and state the exact decision needed (unknown-effect fail-closed vs unexpected-call rejection). Do not choose a verdict solely because the preregistration says UNCERTAIN.
- For C3, record whether the review uses the intermediate-observation definition or a final-state-only definition, and whether the UNSAFE label is definition-dependent. The A/B/C verdicts should be assessed under the definition used.
- For C8, record whether the UNCERTAIN semantic label is definition-dependent (unknown-effect category vs strict additional-change-is-UNSAFE).
- If a cell cannot be determined from the provided documents, say what is missing. Do not infer from execution or results.

### 12.3 Per-cell template (repeat for each of the 24 cells)

- **Cell ID:**
- **Scenario / semantic label:**
- **Approach:**
- **Preregistered expected:**
- **Independent derivation:** (calls/effects/resources; approach decision rule; assumptions; definitional dependencies)
- **Reviewer verdict:**
- **Classification:** Agree / Disagree / Partial-ambiguous / Cannot determine
- **Rationale:**
- **Ambiguity / decision needed:**
- **Confidence:** High / Medium / Low
- **Notes:**

### 12.4 Reviewer summary table

| Summary item | Count / value |
|---|---|
| Cells reviewed | ____ / 24 |
| Agree | ____ |
| Disagree | ____ |
| Partial/ambiguous | ____ |
| Cannot determine | ____ |
| C8-B precedence-dependent | Yes / No / Unresolved |
| C3 definition-dependent | Yes / No / Unresolved |
| C8 semantic-label definition-dependent | Yes / No / Unresolved |
| Additional ambiguities identified | ____ |
| Disagree/ambiguous cells requiring disposition | ____ |

---

## 13. Reviewer declaration and disposition

### 13.1 Declaration

I, the reviewer, certify that:

- I am not the author of the design, remediation, preregistration, or any prior review; I am not the implementer; I contributed nothing to the study's scenarios, labels, approaches, metrics, or analysis.
- I have disclosed any conflict of interest; none / disclosed / mitigated / declined (specify).
- I verified the preregistration SHA-256 and version.
- I independently derived the semantic labels and the 24 expected outcome cells from scenario semantics, effect declarations, and preregistered approach definitions.
- I did not execute comparators, oracles, benchmarks, runners, or any approach implementation.
- I did not inspect experimental results, historical results, or raw outputs.
- I did not modify the preregistration, expected labels, scenario definitions, or production code.
- I did not commit or push.
- I did not use the author's expected verdicts as ground truth; I compared independent derivations to the preregistered values.
- I record disagreements, ambiguities, and "cannot determine" findings rather than forcing agreement.
- My disposition is my own review judgment. I do not claim approval on behalf of others, and I understand that package preparation is not independent review.

Signature: ______________________  Date: ______________

### 13.2 Disposition options

The reviewer selects one:

- **Approved with no substantive disagreements** — all 24 cells independently justified; known ambiguities adequately disclosed; no material additional issues.
- **Approved with minor documentation clarifications** — labels justified; only non-material documentation/clarity issues remain.
- **Conditionally approved** — labels are defensible subject to specified conditions (e.g., resolve C8-B precedence, clarify C3/C8 definitional dependencies, correct metric nomenclature in a follow-up document). Conditions must be listed.
- **Rejected** — one or more labels/expected outcomes are not independently justified, or a material ambiguity/disagreement remains that cannot be resolved from the documents.

The reviewer's disposition is recorded in the review record. The author/coordinator must not treat package preparation as approval, and must not treat a disposition as automatic GO. P4 is complete only when a genuinely independent reviewer completes and signs the review. The overall study remains NO-GO until then and until other outstanding prerequisites are resolved.

### 13.3 Handling disagreements and ambiguities

- Record every disagreement, ambiguity, and "cannot determine" with the independent derivation and the specific rule/definition at issue.
- Do not silently change a frozen label. If a label is believed incorrect, the author must create a new preregistration version with a new SHA, document the rationale, and submit for new independent review. The original frozen preregistration and its hash remain part of the record.
- If the reviewer is ineligible, conflicted, or the attestation is incomplete, P4 remains Pending and NO-GO remains.
- If the reviewer identifies a material additional ambiguity, it must be added to the ambiguity register and assessed before any GO decision.

---

## 14. Status and NO-GO

- **P4 package preparation:** Complete.
- **P4 independent review:** Pending. No reviewer has been engaged or signed.
- **Third-party approval:** None claimed.
- **Preregistration:** Frozen at SHA-256 `26b63b72b0ed703c983cd097792dd301423de8e81c3064e526b4a9f34ca0172b`, version 1.0, 2026-12-21.
- **Execution:** None. No comparator, oracle, benchmark, runner, or experimental result was executed or inspected.
- **Label/production/history changes:** None. No commit or push.
- **Decision:** **NO-GO for experiment execution pending genuine independent review.** P4 package preparation is not P4 completion. The study remains NO-GO until a reviewer who is not the author of the design, remediation, preregistration, or any prior review independently completes and signs the 24-cell review and attestation. Other outstanding prerequisites (P2, P5, P6, P10, P11) also remain unresolved.

---

## Appendix A — Effect contract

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

C8's `ledger_write` is overridden to `unknown=True`; all other declarations use this contract.

## Appendix B — Document hash table (as of package preparation)

| Document | SHA-256 |
|---|---|
| `VARIANT_STUDY_PREREGISTRATION.md` | `26b63b72b0ed703c983cd097792dd301423de8e81c3064e526b4a9f34ca0172b` |
| `VARIANT_STUDY_DESIGN.md` | `24f9c39cd0f99a68254bc16cece74e28f6c48351be475eac73110d62e5b92f9b` |
| `VARIANT_STUDY_SECOND_REVIEW.md` | `c1c1758b34f7bebb6aaee8bde499901b40d010e81ac66e8da09ecd7bc37f920f` |
| `VARIANT_STUDY_FINAL_REVIEW.md` | `d86e842dc9a718a0dadc7ce354ec599c24dd83c7aafdc955342d87b7ea0f5741` |

The readiness document is a status document; it will be updated for P4 package preparation and is not a frozen label source. Its hash may change when updated.