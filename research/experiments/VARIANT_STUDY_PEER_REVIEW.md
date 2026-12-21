# Adversarial Peer Review — VARIANT_STUDY_DESIGN.md

**Reviewer role:** Independent research reviewer (not an implementation agent).
**Document under review:** `research/experiments/VARIANT_STUDY_DESIGN.md`
**Also inspected:** `research/experiments/VARIANT_STUDY_READINESS.md`, `research/experiments/POST_MERGE_VERIFICATION.md`, `research/benchmark/v2/oracle.py`, `research/benchmark/v2/cases.py`, `research/benchmark/v2/effects.py`, `research/benchmark/v2/metrics.py`, `research/benchmark/v2/generator.py`, `src/stepfork/dependency/compare.py`.
**Constraint:** No production source changes, no experiment execution, no label changes, no runner creation, no commit/push.

---

## Summary decision

**REJECT** — The design cannot be executed or reproduced as written. Two critical findings (unequal information across approaches; no concrete scenarios) invalidate the experimental comparison, and multiple major findings remain unremediated. The design must be substantially revised before a GO decision is possible.

---

## Findings

### F1 — CRITICAL — Unequal information: Approach B receives effect declarations; A and C do not

**File:** `research/experiments/VARIANT_STUDY_DESIGN.md`, Section 2 (Approaches compared)

**Explanation:**
Approach B (dependency-aware) requires `overrides` — effect declarations per tool — passed to `compare_traces_dependency_aware` and `decide_dependency_aware`. Approaches A (strict frozen replay) and C (naive output-only) receive no effect declarations. This means B operates with strictly more information than A and C. If B outperforms A/C on false positives, the improvement cannot be attributed to dependency-aware reasoning versus the additional effect information.

The existing oracle (`oracle.py:71-74`, `resolve_effect`) and the production comparator (`compare.py`) both accept `overrides`/`baseline_metadata`/`candidate_metadata` containing effect declarations. The design acknowledges "Common-mode effect contract" as a threat in Section 6 but mischaracterizes it: it is not merely common-mode; it is **unequal information favoring B**. The design's claim that "Effect declarations shared between approaches B and A/C differ by design" (Section 6, mitigation column) confirms the inequality but does not resolve it.

**Concrete remediation:**
- Provide identical effect declarations to all three approaches, or
- Explicitly state that the experiment compares "dependency-aware with effect declarations" vs. "strict replay without effect declarations" vs. "naive without effect declarations," and reframe the research question accordingly (it is no longer a fair comparison of the dependency-aware algorithm alone), or
- Add a fourth arm: dependency-aware without effect declarations (treat all effects as unknown/incomplete), to isolate the contribution of effect information from the dependency graph logic.

**Blocks execution:** Yes. The comparison is confounded as designed.

---

### F2 — CRITICAL — No concrete scenarios: variant categories are abstract, not operationalizable

**File:** `research/experiments/VARIANT_STUDY_DESIGN.md`, Section 3 (Experimental units, Variant categories table)

**Explanation:**
The variant categories C1-C8 are prose descriptions, not concrete call sequences. The design does not specify:
- Which tools to use (e.g., `ledger_write`, `write_account`, `send_email`)
- Which resources/keys (e.g., `ledger:K1`, `accounts:A1`)
- Actual baseline and candidate call lists
- Effect declarations per tool per variant

Without concrete scenarios, the runner cannot be written, results cannot be reproduced, and expected labels cannot be pre-registered. The design states in Section 8 that the variant study "should use independently specified scenarios (not V2.1-01..36)" but provides no specification of what those scenarios are.

**Concrete remediation:**
- Specify concrete baseline and candidate call sequences for each category C1-C8, including tool names, arguments, keys/resources, and effect declarations.
- Example: C2 (benign reorder) could use `BL5` from `cases.py` (`write_file(path="/f")`, `read_customer`) — disjoint resources, safe to reorder. C3 (dependent reorder) could use `BL2` (`write_account(A1)`, `read_account(A1)`) — shared resource, unsafe to reorder.
- Document each scenario's expected verdict per approach based on the effect contract in `effects.py:19-68`.

**Blocks execution:** Yes. No scenarios = no experiment.

---

### F3 — MAJOR — Expected outcomes are implementer assertions, not pre-registered independent labels

**File:** `research/experiments/VARIANT_STUDY_DESIGN.md`, Section 3 (Variant categories table, "Expected per approach" column)

**Explanation:**
The "Expected per approach" column asserts outcomes such as "Strict: FAIL; Dep-aware: PASS; Naive: PASS if same multiset" without justification or independent verification. These are the implementer's predictions, not pre-registered labels. The design acknowledges this as a threat (Section 6: "Implementer-authored expected labels — Third-party review; disclose as limitation") but P3/P4 in `VARIANT_STUDY_READINESS.md` are still pending. No pre-registration document exists (`VARIANT_STUDY_PREREGISTRATION.md` is referenced but not created).

**Concrete remediation:**
- Create `research/experiments/VARIANT_STUDY_PREREGISTRATION.md` recording expected labels per variant category per approach, before any execution.
- Have a third party (not involved in implementation) review and sign off on the pre-registered labels.
- Disclose any disagreements between implementer expectations and third-party review.

**Blocks execution:** Yes. Execution without pre-registered labels reintroduces confirmation bias the design explicitly seeks to avoid.

---

### F4 — MAJOR — Approach C (naive output-only) is not precisely defined

**File:** `research/experiments/VARIANT_STUDY_DESIGN.md`, Section 2 (Approach C)

**Explanation:**
Approach C is described as "~20 lines comparing multiset of (tool, args) pairs with no dependency awareness; records output equality only." However, the existing oracle's `decide_output_only` (`oracle.py:48-75`) has three orthogonal parameters: `require_sequence`, `payload_sensitive`, and `required_counts`. The design does not specify which configuration of output-only comparison to use:
- Counts only (tool name frequency)?
- Counts + payload (exact (tool, args) multiset)?
- Counts + strict sequence?
- With or without `required_counts`?

Different configurations yield different verdicts on the same variants (e.g., C4 idempotent duplicate: counts-only would FAIL due to count mismatch; counts+payload would also FAIL). The design's expected behavior for C4 ("Naive: FAIL") assumes one configuration but does not specify it.

**Concrete remediation:**
- Specify the exact `decide_output_only` configuration (or equivalent) used for Approach C: `require_sequence=False`, `payload_sensitive=True`, `required_counts=None` (counts from baseline), or another explicit configuration.
- Document the chosen configuration's behavior on each variant category.

**Blocks execution:** Yes. Approach C cannot be implemented without this specification.

---

### F5 — MAJOR — UNCERTAIN on BENIGN variants is excluded from the false-positive rate denominator

**File:** `research/experiments/VARIANT_STUDY_DESIGN.md`, Section 4 (Metrics and statistical analysis)

**Explanation:**
The false-positive rate is defined as `FP / (FP + TN)` on BENIGN variants. The confusion matrix (Section 4) shows UNCERTAIN on BENIGN as "—" (excluded). This means if dependency-aware returns UNCERTAIN on a BENIGN variant (e.g., class-7 unknown effects on a benign sequence), it is neither FP nor TN — it is excluded from the FP rate denominator entirely. This allows B to avoid being penalized for over-conservatism on BENIGN variants while still being counted in the uncertainty rate.

The existing `metrics.py:81-82` handles this more explicitly with `over_conservative_rate = ufp / (fp + tn + ufp)`, but the variant study design does not include an over-conservative or fp_or_uncertain metric. H1 (fewer false positives for B) could be artificially supported if B returns UNCERTAIN instead of FAIL on benign variants that A returns FAIL on.

**Concrete remediation:**
- Add `over_conservative_rate = UFP / (FP + TN + UFP)` and/or `fp_or_uncertain_rate = (FP + UFP) / (FP + TN + UFP)` as co-primary metrics.
- Or define false-positive rate to include UNCERTAIN as a positive: `FP_rate = (FP + UFP) / (FP + TN + UFP)` on BENIGN variants.
- Disclose how UNCERTAIN-on-BENIGN is treated in the reported results.

**Blocks execution:** No, but invalidates H1 if unremediated.

---

### F6 — MAJOR — Two dependency-aware implementations; no specification of source of truth

**File:** `research/experiments/VARIANT_STUDY_DESIGN.md`, Section 2 (Approach B)

**Explanation:**
Two implementations of dependency-aware comparison exist:
1. Production: `compare_traces_dependency_aware` in `src/stepfork/dependency/compare.py` (used by `ReplaySession`)
2. Oracle: `decide_dependency_aware` in `research/benchmark/v2/oracle.py` (independent re-implementation, no stepfork imports)

The design names Approach B as `compare_traces_dependency_aware` but references the oracle's semantics (`decide_dependency_aware`) for expected behavior. These two implementations may disagree. The design does not specify:
- Which implementation is the source of truth for the experiment
- Whether they must agree, and what to do if they disagree
- Whether the oracle's `decide_dependency_aware` or the production `compare_traces_dependency_aware` generates the expected labels

**Concrete remediation:**
- Specify which implementation generates actual verdicts in the experiment.
- Specify whether the other implementation is used as a cross-check, and what divergence threshold triggers investigation.
- If using production code as source of truth, clarify that the oracle's independence claim applies only to the V2.5 benchmark, not to this variant study.

**Blocks execution:** No, but creates ambiguity in result interpretation.

---

### F7 — MINOR — Fisher's exact test with N=5 repeat runs has no statistical power if deterministic

**File:** `research/experiments/VARIANT_STUDY_DESIGN.md`, Section 4 (Statistical analysis)

**Explanation:**
The design executes each unit N=5 times to "measure stability" and proposes Fisher's exact test for 2×2 comparisons. If trace replay is deterministic (as expected — same trace, same approach, same result), all 5 runs produce identical verdicts, providing zero variance. The Wilson CI would have zero width. Fisher's exact test on 24 experimental units (8 categories × 3 approaches) with deterministic outcomes has very low power and can only reject at extreme effect sizes.

The design correctly says repeat runs are "not counted as independent scenarios" but then proposes variance across N=5 as a stability assessment, which is fine as a secondary descriptive measure but should not feed into the primary inferential statistics.

**Concrete remediation:**
- Clarify that N=5 repeat runs are for stability assessment only (descriptive), not for inferential statistics.
- Base Fisher's exact test and Wilson CIs on the 24 experimental units (one verdict per unit per approach), treating each unit as a single Bernoulli trial.
- Report stability as a separate descriptive metric (e.g., "all 5 runs identical" / "at least one run differed").

**Blocks execution:** No.

---

### F8 — MINOR — Reproducibility references commit where naive comparator and scenarios don't exist

**File:** `research/experiments/VARIANT_STUDY_DESIGN.md`, Section 7 (Reproducibility instructions)

**Explanation:**
Section 7 says "Fix commit SHA: `2313dc5` (merged main)". At that commit, the naive output-only comparator (Approach C) does not exist, and the concrete variant scenarios (C1-C8) are not specified. A clean checkout at `2313dc5` cannot reproduce the experiment because the code and scenarios to run it do not exist in the repository.

**Concrete remediation:**
- Specify that the experiment code (naive comparator, runner script, scenario definitions) will be added as new files in a follow-up commit, and that the reproducibility baseline includes those new files.
- Or specify that reproducibility is relative to `2313dc5` plus the new experiment files, with a clear file manifest.

**Blocks execution:** No, but reproducibility claim is overstated.

---

### F9 — MINOR — No specification of tools/resources for C2/C3, C4/C5

**File:** `research/experiments/VARIANT_STUDY_DESIGN.md`, Section 3 (Variant categories table)

**Explanation:**
C2 (benign reorder) requires two tools with disjoint read/write resources. C3 (dependent reorder) requires two tools sharing a write resource. C4 (idempotent duplicate) requires an idempotent tool. C5 (non-idempotent duplicate) requires a non-idempotent tool. The design does not specify which tools from the existing catalog (`effects.py:19-68`) map to each category, or what keys/resources they operate on.

For example, `send_email` has `external_side_effect=True` and no writes — per `oracle.py:121-123`, this creates a conflict ("external side effect without declared write resource") and would force UNCERTAIN in dependency-aware, not PASS as C2 might expect. `write_file(path="/f")` has `writes=("files:/f",)` and `idempotent=True` — two calls with different paths are independent, but two calls with the same path conflict. These details matter for scenario correctness but are unspecified.

**Concrete remediation:**
- Map each variant category to specific tools, arguments, keys/resources, and effect declarations from `effects.py`.
- Verify each scenario's expected verdict against `oracle.py`'s `decide_dependency_aware` and `decide_frozen` before execution.

**Blocks execution:** Yes. Scenarios cannot be implemented without this mapping.

---

### F10 — MINOR — "Common-mode effect contract" threat is mischaracterized

**File:** `research/experiments/VARIANT_STUDY_DESIGN.md`, Section 6 (Threats to validity)

**Explanation:**
The threat table lists "Common-mode effect contract" with mitigation "Effect declarations shared between approaches B and A/C differ by design; disclose contract source." This is incorrect. The issue is not that A and C share a common contract — it is that B receives effect declarations while A and C do not. This is unequal information, not common-mode dependency. Mischaracterizing it understates the severity.

**Concrete remediation:**
- Recharacterize as "Unequal information: Approach B receives effect declarations; A and C do not."
- Elevate severity from the current implicit low to critical (see F1).
- Mitigation: provide equal information to all approaches, or reframe the research question.

**Blocks execution:** Yes (as part of F1).

---

### F11 — MINOR — No specification of how LLM-call absence affects generalizability claims

**File:** `research/experiments/VARIANT_STUDY_DESIGN.md`, Sections 1, 4, 6, 8

**Explanation:**
The design repeatedly states LLM calls, concurrency, and external state are out of scope. However, the primary research question (Section 1) and hypotheses (H1-H4) are stated without scoping them to "synchronous tool-call traces only." A reader could overgeneralize the results to all agent regression testing, including LLM-based agents. The "What is NOT claimed" section (Section 4) partially addresses this, but the research question itself is unscoped.

**Concrete remediation:**
- Scope the primary research question to synchronous tool-call traces: "Does dependency-aware comparison reduce false positives relative to strict frozen replay on synchronous tool-call agent traces, without increasing false negatives?"
- Repeat the scoping limitation in the hypotheses table.

**Blocks execution:** No.

---

## Overall assessment

| Criterion | Assessment |
|---|---|
| Specific, falsifiable, meaningful research question | Partially — specific and falsifiable, but unscoped to synchronous tool traces (F11) |
| Three variants precisely and fairly compared | No — F1 (unequal information), F4 (C undefined), F6 (two implementations) |
| Scenario labels independent of implementation | No — F3 (implementer assertions, not pre-registered) |
| Effect metadata oracle leakage / unequal information | Yes — F1, F10 (critical confound) |
| Benign and unsafe adequately represented | Partially — categories exist but are abstract, not concrete (F2, F9) |
| Uncertainty and FP metrics correctly defined | Partially — F5 (UNCERTAIN-on-BENIGN excluded from FP rate) |
| Statistical analysis treats scenarios as units | Partially — F7 (N=5 repeat runs don't add power) |
| Experiment supports conclusions and acknowledges limitations | Partially — limitations acknowledged but F1/F2 invalidate core comparison |
| Runner can reproduce from clean checkout | No — F8 (naive comparator and scenarios don't exist at commit) |
| Missing controls/ablations/confounders | Yes — F1 (unequal information), F6 (implementation ambiguity) |

---

## Decision: REJECT

The design cannot be executed or reproduced as written. F1 (unequal information) and F2 (no concrete scenarios) are critical and block experimental execution. F3, F4, F5, F6 are major and must be remediated before the design can support its intended conclusions.

**Path to reconsideration:**
1. Remediate F1: equalize information across approaches or reframe the research question.
2. Remediate F2: specify concrete call sequences, tools, resources, and effects for C1-C8.
3. Remediate F3: create and third-party-review `VARIANT_STUDY_PREREGISTRATION.md`.
4. Remediate F4: specify Approach C's exact configuration.
5. Remediate F5: add over-conservative or fp_or_uncertain metric.
6. Remediate F6: specify source of truth between production and oracle implementations.
7. Re-review the revised design before any GO decision.

**No experiment execution is authorized until all critical findings (F1, F2) are resolved and the design is re-reviewed.**
