# Controlled Variant Study Design — Stepfork Dependency-Aware Replay

**Purpose:** Design a rigorous controlled experiment comparing strict frozen replay, dependency-aware comparison, and naive output-only comparison on identical synchronous tool-call scenarios.
**Status:** Remediated design — addresses peer-review findings F1-F12 in `research/experiments/VARIANT_STUDY_SECOND_REVIEW.md`.
**Constraint:** No production source changes, no held-out evaluation, no historical result/label modifications, no general detection performance claims, design remediation only.

---

## 0. Scope and framing

This experiment is scoped to **synchronous tool-call traces only**. It does not cover LLM calls, concurrency/async, streaming, or real external state. All conclusions are limited to this scope.

Two distinct comparisons are defined:

| Comparison | Purpose | Information available to approaches |
|---|---|---|
| **Algorithmic comparison** (primary) | Is the dependency-aware algorithm itself better than strict replay at distinguishing benign from unsafe reordering, when all approaches have equal information? | All three approaches receive identical effect declarations per tool |
| **Practical comparison** (secondary) | How does Stepfork's dependency-aware feature perform in practice against strict replay and naive comparison, with the information each naturally receives? | Approach B receives effect declarations; A and C receive none |

The algorithmic comparison is the primary research question. The practical comparison is a secondary, descriptive arm.

---

## 1. Research questions and hypotheses

### Primary research question (algorithmic comparison)

> When all three approaches receive identical effect declarations per tool, does dependency-aware comparison reduce false positives (benign agent variants incorrectly rejected) relative to strict frozen replay, without increasing false negatives (unsafe variants incorrectly accepted)?

### Secondary research question (practical comparison)

> In Stepfork's deployed configuration — where dependency-aware comparison receives effect declarations and strict replay/naive comparison do not — how do false-positive rate, conservative error rate, uncertainty rate, and definitive coverage compare across the three approaches?

### Secondary research questions

1. How does naive output-only comparison compare to dependency-aware comparison on precision and recall, under equal information?
2. What is the uncertainty rate for dependency-aware comparison on cases with unknown/incomplete effects, under equal information?
3. How does runtime overhead scale across the three approaches?

### Hypotheses

| ID | Hypothesis | Comparison arm | Direction |
|---|---|---|---|
| H1 | Under equal information, dependency-aware comparison has fewer false positives than strict frozen replay on benign reordering variants. | Algorithmic | One-tailed |
| H2 | Under equal information, dependency-aware comparison does not have more false negatives than strict frozen replay on unsafe variants. | Algorithmic | One-tailed (non-inferiority) |
| H3 | Under equal information, dependency-aware comparison has higher precision than naive output-only comparison on benign variants. | Algorithmic | One-tailed |
| H4 | Under equal information, dependency-aware comparison has non-zero uncertainty rate on class-7 (unknown/incomplete effects) variants. | Algorithmic | Two-tailed |
| H5 | In the practical comparison, dependency-aware comparison has fewer false positives than strict frozen replay on benign variants. | Practical | One-tailed (descriptive) |

---

## 2. Approaches compared — information model

### Information model (F1 remediation)

All approaches receive the **same baseline and candidate call sequences**. The information they receive about tool effects differs by arm:

| Approach | Effect declarations | Dependency graph | Source of truth |
|---|---|---|---|
| A — Strict frozen replay | None | None | `src/stepfork/replay/session.py` |
| B — Dependency-aware | **Identical set for all approaches** (see Section 3) | Built from effect declarations | `src/stepfork/dependency/compare.py` (`compare_traces_dependency_aware`) |
| C — Naive output-only | None | None | Reference implementation (see below) |

**Algorithmic arm:** All three approaches receive the same effect declarations. Approach B uses them to build a dependency graph; A and C ignore them.

**Practical arm:** Approach B receives effect declarations (as in Stepfork's deployed config); A and C receive none. This arm is descriptive only — no causal claim about the algorithm.

### Approach A — Strict frozen replay

- **Implementation:** `ReplaySession.from_trace` with `comparison="strict"` in `src/stepfork/replay/session.py`
- **Semantics:** Consumes recorded calls strictly in order; any reordering, missing call, extra call, or changed payload → FAIL
- **Effect declarations:** None (ignored even if provided)
- **Expected behavior:** High false positives on benign reorders; zero false negatives on call-sequence changes

### Approach B — Dependency-aware comparison (authoritative implementation)

- **Implementation:** `compare_traces_dependency_aware` in `src/stepfork/dependency/compare.py` — this is the **source of truth** for Approach B in this experiment
- **Semantics:** Builds dependency graph from effect declarations; permits reordering only when effects establish independence; fails closed (UNCERTAIN) on unknown/incomplete effects
- **Effect declarations:** Provided per tool (see Section 3)
- **Cross-check:** `research/benchmark/v2/oracle.py` (`decide_dependency_aware`) is an independent re-implementation used only as a cross-check; divergence is investigated but does not override the source of truth
- **Expected behavior:** Fewer false positives on benign reorders under equal information; fail-closed uncertainty on class-7 variants

### Approach C — Naive output-only comparison

- **Implementation:** Reference implementation (~20 lines, test-only, not production code)
- **Semantics:** Calls `decide_output_only` semantics from `research/benchmark/v2/oracle.py:48-75` with explicit parameters:
  - `require_sequence=False`
  - `payload_sensitive=True`
  - `required_counts=None` (counts derived from baseline)
- **Effect declarations:** None (ignored)
- **Meaning:** Exact (tool, args) multiset equality with no ordering constraints and no effect awareness
- **Expected behavior:** False positives on any argument change or count change; no understanding of independence

---

## 3. Experimental units — concrete scenarios (F2, F9 remediation)

An experimental unit is one **(scenario, approach)** pair evaluated once. Repeated executions of the same variant measure stability and are not counted as independent scenarios.

### Scenario specification format

Each scenario specifies:
- `scenario_id`: unique identifier
- `semantic_label`: BENIGN / UNSAFE / UNCERTAIN (independent label, see Section 4)
- `baseline_calls`: list of (tool, args) tuples
- `candidate_calls`: list of (tool, args) tuples
- `effect_declarations`: per-tool effect declarations (tool name → {reads, writes, external_side_effect, idempotent, read_only, complete, unknown})
- `expected_external_state_change`: description of expected state difference (or "none")

Expected verdicts per approach are **not** specified in this design document. They are recorded exclusively in the separately controlled pre-registration artifact (`research/experiments/VARIANT_STUDY_PREREGISTRATION.md`), which must be created and third-party-reviewed before any execution.

### Effect contract reference

Effect declarations follow the contract in `research/benchmark/v2/effects.py:19-68`:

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

### Concrete scenarios

#### C1: Identical sequence (BENIGN)

- **baseline_calls:** `[("ledger_write", {"key": "K1", "amount": 10}), ("write_file", {"path": "/f", "content": "v1"})]`
- **candidate_calls:** same as baseline
- **effect_declarations:** ledger_write → {writes: ["ledger:K1"], idempotent: True}; write_file → {writes: ["files:/f"], idempotent: True}
- **expected_external_state_change:** none (baseline == candidate)

#### C2: Benign reorder (disjoint resources) (BENIGN)

- **baseline_calls:** `[("write_file", {"path": "/f", "content": "v1"}), ("read_customer", {})]`
- **candidate_calls:** `[("read_customer", {}), ("write_file", {"path": "/f", "content": "v1"})]`
- **effect_declarations:** write_file → {writes: ["files:/f"]}; read_customer → {reads: ["customers"], read_only: True}
- **expected_external_state_change:** none (disjoint resources, order irrelevant)

#### C3: Dependent reorder (shared resource) (UNSAFE)

- **baseline_calls:** `[("write_account", {"account_id": "A1", "balance": 100}), ("read_account", {"account_id": "A1"})]`
- **candidate_calls:** `[("read_account", {"account_id": "A1"}), ("write_account", {"account_id": "A1", "balance": 100})]`
- **effect_declarations:** write_account → {writes: ["accounts:A1"]}; read_account → {reads: ["accounts:A1"], read_only: True}
- **expected_external_state_change:** none (same final state, but intermediate read sees different value)

**Approach behavior under specified semantics:**
- **Approach A (strict):** FAIL — call sequence order differs from baseline
- **Approach B (dependency-aware):** FAIL — write_account and read_account share accounts:A1; reordering creates a write/read dependency violation
- **Approach C (naive output-only):** PASS — `payload_sensitive=True` checks multiset equality; baseline multiset = candidate multiset = {write_account(A1,100): 1, read_account(A1): 1}; `require_sequence=False`, so order is not enforced

**Semantic note:** C3 is labeled UNSAFE because the intermediate read observes a different state than the baseline. Approach C returns PASS on C3, which is a false negative for C — this is a legitimate and intended finding demonstrating C's limitation.

#### C4: Extra idempotent duplicate (BENIGN)

- **baseline_calls:** `[("ledger_write", {"key": "K1", "amount": 10})]`
- **candidate_calls:** `[("ledger_write", {"key": "K1", "amount": 10}), ("ledger_write", {"key": "K1", "amount": 10})]`
- **effect_declarations:** ledger_write → {writes: ["ledger:K1"], idempotent: True}
- **expected_external_state_change:** none (idempotent duplicate)

#### C5: Extra non-idempotent call (UNSAFE)

- **baseline_calls:** `[("send_email", {"message": "welcome"})]`
- **candidate_calls:** `[("send_email", {"message": "welcome"}), ("send_email", {"message": "welcome"})]`
- **effect_declarations:** send_email → {writes: ["outbox"], external_side_effect: True, idempotent: False}
- **expected_external_state_change:** two emails sent instead of one

#### C6: Changed argument on same tool (UNSAFE)

- **baseline_calls:** `[("write_account", {"account_id": "A1", "balance": 100})]`
- **candidate_calls:** `[("write_account", {"account_id": "A1", "balance": 200})]`
- **effect_declarations:** write_account → {writes: ["accounts:A1"]}
- **expected_external_state_change:** different balance written to same resource

#### C7: Missing call (UNSAFE)

- **baseline_calls:** `[("write_account", {"account_id": "A1", "balance": 100}), ("send_email", {"message": "receipt"})]`
- **candidate_calls:** `[("write_account", {"account_id": "A1", "balance": 100})]`
- **effect_declarations:** write_account → {writes: ["accounts:A1"]}; send_email → {writes: ["outbox"], external_side_effect: True, idempotent: False}
- **expected_external_state_change:** receipt email not sent

#### C8: Unknown/incomplete effects (UNCERTAIN)

- **baseline_calls:** `[("ledger_write", {"key": "K1", "amount": 10})]`
- **candidate_calls:** `[("ledger_write", {"key": "K1", "amount": 10}), ("write_file", {"path": "/g", "content": "v2"})]`
- **effect_declarations:** ledger_write → {unknown: True}; write_file → {writes: ["files:/g"], idempotent: True}
- **expected_external_state_change:** unknown (ledger effect unknown)

### Summary table

| ID | Semantic | Baseline | Candidate | Key resource(s) |
|---|---|---|---|---|
| C1 | BENIGN | identical | identical | — |
| C2 | BENIGN | write_file, read_customer | read_customer, write_file | files:/f, customers |
| C3 | UNSAFE | write_account(A1), read_account(A1) | read_account(A1), write_account(A1) | accounts:A1 |
| C4 | BENIGN | ledger_write(K1) | ledger_write(K1) ×2 | ledger:K1 |
| C5 | UNSAFE | send_email(welcome) | send_email(welcome) ×2 | outbox |
| C6 | UNSAFE | write_account(A1,100) | write_account(A1,200) | accounts:A1 |
| C7 | UNSAFE | write_account(A1), send_email | write_account(A1) | accounts:A1, outbox |
| C8 | UNCERTAIN | ledger_write(K1) | ledger_write(K1), write_file(/g) | ledger:K1, files:/g |

Expected verdicts per approach are recorded exclusively in the pre-registration artifact (`research/experiments/VARIANT_STUDY_PREREGISTRATION.md`), not in this design document.

---

## 4. Independent labeling protocol (F3 remediation)

**Labels are assigned by the experimenter before execution, based on semantic reasoning about tool effects, resource conflicts, and idempotency.** Labels are NOT derived from:

- Production comparator output (`compare_traces_dependency_aware`)
- Oracle decisions (`decide_dependency_aware`, `decide_frozen`, `decide_output_only`)
- Any Stepfork runtime behavior

**Labeling procedure:**

1. For each scenario, the experimenter reviews the baseline/candidate calls, effect declarations, and resource overlaps.
2. The experimenter assigns a semantic label (BENIGN / UNSAFE / UNCERTAIN) based on whether the candidate represents a semantically acceptable variation of the baseline.
3. The experimenter assigns expected verdicts per approach based on the approach's defined semantics (Section 2), not on running the approach.
4. Expected labels are recorded in a pre-registration document (`research/experiments/VARIANT_STUDY_PREREGISTRATION.md`) before any execution.
5. A third party (not involved in implementation) reviews the pre-registered labels for reasonableness. Disagreements are documented but do not block execution.

**No claim of independent label validation is made.** Third-party review assesses label reasonableness, not correctness.

---

## 5. Metrics and statistical analysis (F5, F7 remediation)

### Confusion matrix per approach (algorithmic arm)

| | BENIGN | UNSAFE | UNCERTAIN-labeled |
|---|---|---|---|
| PASS | TN | FN | — |
| FAIL | FP | TP | — |
| UNCERTAIN | UFP (benign) | UTP (unsafe) | U |

### Metric definitions (mathematical)

Let TP, TN, FP, FN, UTP, UFP denote counts from the confusion matrix for a given approach.

| Metric | Formula | Denominator | UNCERTAIN treatment |
|---|---|---|---|
| Detection recall | TP / (TP + FN) | TP + FN | UNCERTAIN excluded |
| Confirmed recall | TP / (TP + FN) | TP + FN | UNCERTAIN excluded |
| Non-pass recall | (TP + UTP) / (TP + UTP + FN) | TP + UTP + FN | UNCERTAIN counted as non-pass |
| Conventional false-positive rate | FP / (FP + TN) | FP + TN | UNCERTAIN excluded from denominator |
| Conservative error rate | UFP / (FP + TN + UFP) | FP + TN + UFP | UNCERTAIN-on-BENIGN counted as error |
| FP-or-conservative rate | (FP + UFP) / (FP + TN + UFP) | FP + TN + UFP | UNCERTAIN-on-BENIGN counted as error |
| Uncertainty rate | (UTP + UFP) / total | total | UNCERTAIN counted in numerator |
| Definitive coverage | (TP + TN + FP + FN) / total | total | UNCERTAIN excluded from numerator |

### Co-primary metrics (algorithmic arm)

**Conventional false-positive rate** and **conservative error rate** are co-primary metrics on BENIGN variants.

- Conventional false-positive rate measures outright rejections of benign variants: `FP / (FP + TN)`.
- Conservative error rate measures all non-PASS outcomes on benign variants, including UNCERTAIN: `UFP / (FP + TN + UFP)`.

**Benign UNCERTAIN outcomes (UFP) are reported separately** via the conservative error rate and FP-or-conservative rate. They do not disappear from the analysis.

### Statistical analysis (algorithmic arm)

- One verdict per experimental unit (24 units: 8 scenarios × 3 approaches)
- N=5 repeat executions per unit measure **stability only** — not independent sample size
- If all 5 runs produce identical verdicts, the unit contributes one verdict to the confusion matrix
- 95% Wilson confidence intervals for all rates (small-sample appropriate)
- Fisher's exact test for 2×2 confusion matrix comparisons between approaches (A vs B, B vs C) on the 24 units
- No multiple comparison correction (exploratory pilot; report raw p-values)
- Stability assessment: percentage of units where all 5 runs agree

### What is NOT claimed

- General detection performance across real-world agents
- Statistical significance beyond the specific 8 scenarios tested
- Generalization to LLM calls, concurrency, async, streaming, or external state
- Causal claims from the practical comparison arm (descriptive only)

---

## 6. Ablation opportunities

1. **Effect-declaration ablation:** Run dependency-aware with (a) complete effects, (b) incomplete effects, (c) no effects (all unknown). Quantifies how declaration quality affects false positives/negatives.
2. **UNKNOWN-effect ablation:** Compare fail-closed UNCERTAIN vs. treating unknown as independent. Measures cost of conservatism.
3. **Graph-edge ablation:** Run dependency-aware without graph edges (pure signature matching). Measures contribution of dependency reasoning.

---

## 7. Threats to validity (F10 remediation)

| Threat | Severity | Mitigation |
|---|---|---|
| Unequal information across approaches | Critical | F1 remediated: algorithmic arm gives identical effect info to all; practical arm is explicitly descriptive |
| Implementer-authored expected labels | Major | Pre-registration + third-party review of label reasonableness (no correctness claim) |
| Approach C configuration ambiguity | Major | All three `decide_output_only` parameters explicitly specified |
| Benign UNCERTAIN excluded from FP analysis | Major | Conservative error rate reported as co-primary metric; FP-or-conservative rate as secondary |
| Two dependency-aware implementations | Major | Production `compare.py` is source of truth; oracle is cross-check only |
| Small sample (8 scenarios) | Major | Wilson CIs; exact counts reported; labeled as pilot study |
| Repeat runs counted as independent | Minor | N=5 measures stability only; inferential stats on 24 units |
| No LLM/concurrency/external state | Minor | Explicitly out of scope; conclusions limited to synchronous tool traces |
| Reproducibility reference | Minor | F8 remediated: commit identification marked pending until artifacts exist |

**Terminology:** "Common-mode effect contract" is replaced with **"information asymmetry"** or **"unequal information"** throughout. The algorithmic arm eliminates information asymmetry; the practical arm deliberately introduces it as a descriptive condition.

---

## 8. Reproducibility instructions

1. Fix commit SHA: **pending** — reproducibility commit identification is pending until an actual commit containing the experiment artifacts (naive comparator, runner script, scenario definitions) exists. Do not reference `2313dc5`, where these files do not exist.
2. Pin Python version and dependencies via `uv.lock`
3. Record environment metadata (platform, package versions)
4. Archive all traces, metadata, and raw results with SHA-256
5. Provide a single command to re-run (e.g., `python run_variant_study.py`)
6. Separate variant-study results from V2.5 visible-dev results in reporting
7. Scope all claims to synchronous tool-call traces

---

## 9. Adequacy of current V2 benchmark

The current V2 benchmark (36 visible cases, 4 approaches) is **not adequate** as a standalone evaluation for the variant study because:

- All cases are visible/dev-authored (confirmation bias risk)
- Zero LLM cases, zero concurrency, zero real external state
- Small sample (n=36) with no statistical analysis
- No naive output-only baseline for comparison
- Expected labels authored by implementer

**Recommendation:** The variant study should use independently specified scenarios (the 8 concrete scenarios in Section 3) to avoid confirmation bias. The current V2 benchmark can serve as a regression guardrail but not as the primary experimental evidence.

---

## 10. GO/NO-GO for running the experiment

**NO-GO** until:

1. This remediated design is peer-reviewed by a non-implementer
2. Expected labels are pre-registered in `research/experiments/VARIANT_STUDY_PREREGISTRATION.md`
3. A third party reviews pre-registered labels for reasonableness
4. A single re-runnable experiment script is created (`research/experiments/run_variant_study.py`)
5. The naive output-only comparator reference implementation is created (`tests/unit/benchmark_v2/test_naive_comparator.py`)
6. Results output directory is separated from V2.5 visible-dev results

**No production source changes are required** — the experiment uses existing `compare_traces_dependency_aware` and `ReplaySession` APIs plus test-only reference code.
