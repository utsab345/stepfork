# Second Adversarial Peer Review — Remediated Variant Study Design

**Reviewer role:** Independent research reviewer (not an implementation agent).
**Documents under review:**
- `research/experiments/VARIANT_STUDY_DESIGN.md` (remediated)
- `research/experiments/VARIANT_STUDY_REMEDIATION.md`
- `research/experiments/VARIANT_STUDY_READINESS.md`
**Original review:** `research/experiments/VARIANT_STUDY_PEER_REVIEW.md`
**Also inspected:** `research/benchmark/v2/oracle.py`, `research/benchmark/v2/effects.py`, `src/stepfork/dependency/compare.py`
**Constraint:** No production source changes, no experiment execution, no label changes, no runner/naive comparator creation, no commit/push. Remediation report assertions treated as claims to verify, not proof.

---

## Summary decision

**APPROVE WITH CONDITIONS**

The remediated design addresses all 11 findings from the first review, but two conditions must be corrected before the design can be considered execution-ready:

1. **C3 expected_verdict_C contradiction** (Section 3): The scenario detail states `expected_verdict_C: FAIL` but the accompanying commentary and the summary table both conclude C=PASS on C3 (consistent with C's specified parameters: `payload_sensitive=True`, `require_sequence=False`, same multiset). This internal contradiction must be fixed.

2. **Expected verdicts embedded in design document** (Section 3): Each scenario lists `expected_verdict_A/B/C`, which are implementer assertions. Section 4's labeling protocol says labels should be pre-registered separately and not derived from comparator outputs. Having them embedded in the design document undermines the independence claim. They should be moved exclusively to the pre-registration document.

Additionally, one minor clarification is recommended (not blocking):
- **FP rate denominator** (Section 5): The false-positive rate remains `FP / (FP + TN)` on BENIGN variants, excluding UFP. The over-conservative rate and FP-or-uncertain rate are added as separate metrics, but H1 ("fewer false positives") still uses the FP rate that lets B avoid penalty for UNCERTAIN-on-BENIGN. Either include UFP in the FP rate denominator or explicitly state H1 uses FP rate excluding UFP with over-conservative rate as co-primary.

---

## Detailed findings

### F1 — CRITICAL — Unequal information across approaches

**Original problem:** Approach B receives effect declarations; A and C do not, creating information asymmetry that confounds the comparison.

**Resolution status: RESOLVED**

**Evidence:** `research/experiments/VARIANT_STUDY_DESIGN.md`, Section 0 ("Scope and framing") and Section 2 ("Approaches compared — information model").

The design now defines two distinct comparison arms:

| Arm | Purpose | Information model |
|---|---|---|
| Algorithmic (primary) | Is the dependency-aware algorithm itself better? | All three approaches receive identical effect declarations per tool |
| Practical (secondary) | How does Stepfork's deployed config perform? | B receives effect declarations; A and C receive none |

Section 2's information model table explicitly states:
- A: Effect declarations = None
- B: Effect declarations = "Identical set for all approaches"
- C: Effect declarations = None

And the text states: "Algorithmic arm: All three approaches receive the same effect declarations. Approach B uses them to build a dependency graph; A and C ignore them."

**Verification:** The design no longer conflates the two arms. The algorithmic comparison (H1-H4) operates under equal information. The practical comparison (H5) is explicitly labeled descriptive only. The "unequal information" threat is correctly characterized in Section 7 as "Critical" severity with the appropriate mitigation.

**Assessment:** F1 is resolved. The two-arm model genuinely isolates algorithmic performance from metadata availability.

---

### F2 — CRITICAL — No concrete scenarios

**Original problem:** Variant categories C1-C8 were abstract prose descriptions with no concrete call sequences, tools, resources, keys, or effect declarations.

**Resolution status: PARTIALLY RESOLVED**

**Evidence:** `research/experiments/VARIANT_STUDY_DESIGN.md`, Section 3 ("Experimental units — concrete scenarios").

The design now specifies 8 concrete scenarios (C1-C8), each with:
- Exact baseline and candidate call lists (tool name + args)
- Exact effect declarations per tool
- Expected external-state changes
- Expected verdicts per approach

**However, there is an internal contradiction in C3:**

In the C3 scenario detail (lines 150-162):
```
- **expected_verdict_C:** FAIL (different (tool,args) sequence order — wait, counts are same, payload_sensitive checks multiset which is same, require_sequence=False... hmm)

  Actually for C: payload_sensitive=True checks multiset equality. baseline multiset = {write_account(A1,100): 1, read_account(A1): 1}. candidate multiset = same. require_sequence=False. So C would PASS. But semantically this is UNSAFE. So expected_verdict_C should be PASS (false negative for C), which demonstrates C's limitation. Let me set expected_verdict_C: PASS (C does not detect order violations).
```

The `expected_verdict_C` field says `FAIL`, but the commentary immediately contradicts itself and concludes C would `PASS`. The summary table (line 220) also says `PASS (FN for C)`.

**Required corrective action:** Change C3's `expected_verdict_C` from `FAIL` to `PASS` to match C's actual specified behavior (`payload_sensitive=True`, `require_sequence=False`, identical multiset → PASS) and the summary table.

**Assessment:** F2 is partially resolved. All 8 scenarios are now concrete and operationalizable, but C3 contains an internal contradiction that must be fixed before execution.

---

### F3 — MAJOR — Expected labels are implementer assertions

**Original problem:** Expected outcomes were implementer predictions without independent verification or pre-registration.

**Resolution status: PARTIALLY RESOLVED**

**Evidence:** `research/experiments/VARIANT_STUDY_DESIGN.md`, Section 4 ("Independent labeling protocol").

The design now establishes:
1. Labels assigned by experimenter before execution, based on semantic reasoning (not from comparator outputs)
2. Labels NOT derived from production comparator output, oracle decisions, or Stepfork runtime behavior
3. Expected labels recorded in `research/experiments/VARIANT_STUDY_PREREGISTRATION.md` before execution
4. Third-party review of pre-registered labels for reasonableness
5. No claim of independent label validation

**However:** Each scenario in Section 3 still embeds `expected_verdict_A/B/C` directly in the design document (e.g., "expected_verdict_A: PASS", "expected_verdict_B: PASS"). These are implementer assertions embedded in the primary design document, not just in the separate pre-registration file. While Section 4 says labels should be pre-registered separately, the design document itself contains them.

**Verification of label independence:** The expected verdicts can be independently established without consulting comparator outputs:
- C1: Identical sequences → all PASS (trivially derivable from semantics)
- C2: Disjoint resources → B permits reorder (derivable from effect contract); A rejects order change; C matches multiset
- C3: Shared resource → B rejects dependent reorder; A rejects order change; C matches multiset → PASS (FN)
- C4-C7: Derivable from effect idempotency, count matching, and resource conflict rules
- C8: Unknown effect → B fails closed → UNCERTAIN

The labels are semantically derivable, not comparator-derived. But they are still embedded in the design document rather than exclusively in the pre-registration document.

**Required corrective action:** Remove `expected_verdict_A/B/C` from the scenario specifications in Section 3, or clearly mark them as preliminary assessments that will be superseded by the pre-registration document. The pre-registration document (`VARIANT_STUDY_PREREGISTRATION.md`) should be the authoritative source of expected labels.

**Assessment:** F3 is partially resolved. The labeling protocol is well-defined, but expected verdicts remain embedded in the design document, partially undermining the independence claim.

---

### F4 — MAJOR — Approach C not precisely defined

**Original problem:** Approach C's `decide_output_only` configuration (`require_sequence`, `payload_sensitive`, `required_counts`) was unspecified.

**Resolution status: RESOLVED**

**Evidence:** `research/experiments/VARIANT_STUDY_DESIGN.md`, Section 2 ("Approach C — Naive output-only comparison").

The design explicitly specifies:
- `require_sequence=False`
- `payload_sensitive=True`
- `required_counts=None` (counts derived from baseline)

This maps to `research/benchmark/v2/oracle.py:48-75` `decide_output_only` semantics.

**Assessment:** F4 is resolved. Approach C is precisely defined and implementable without interpretation.

---

### F5 — MAJOR — Benign UNCERTAIN excluded from FP analysis

**Original problem:** False-positive rate (`FP / (FP + TN)`) excluded UNCERTAIN-on-BENIGN outcomes, allowing over-conservatism to disappear.

**Resolution status: PARTIALLY RESOLVED**

**Evidence:** `research/experiments/VARIANT_STUDY_DESIGN.md`, Section 5 ("Metrics and statistical analysis").

The design adds:
- **Over-conservative rate:** `UFP / (FP + TN + UFP)` on BENIGN variants
- **FP-or-uncertain rate:** `(FP + UFP) / (FP + TN + UFP)` on BENIGN variants
- Statement: "Benign UNCERTAIN outcomes (UFP) are reported separately via over-conservative rate and FP-or-uncertain rate. They do not disappear from the analysis."

**However:** The false-positive rate remains defined as `FP / (FP + TN)` on BENIGN variants — UFP is still excluded from the denominator. H1 ("dependency-aware comparison has fewer false positives than strict frozen replay on benign reordering variants") uses this FP rate. B could return UNCERTAIN instead of FAIL on benign variants, showing a lower FP rate while having a high over-conservative rate. H1 could be artificially supported.

**Required corrective action:** Either:
1. Include UFP in the FP rate denominator: `FP_rate = (FP + UFP) / (FP + TN + UFP)`, or
2. Explicitly state that H1 uses FP rate excluding UFP, with over-conservative rate as a co-primary metric that must not increase.

**Assessment:** F5 is partially resolved. Separate metrics exist, but the primary FP rate still allows UFP to disappear from false-positive analysis.

---

### F6 — MAJOR — Two dependency-aware implementations

**Original problem:** Production `compare.py` and oracle `oracle.py` both implement dependency-aware comparison with no source of truth specified.

**Resolution status: RESOLVED**

**Evidence:** `research/experiments/VARIANT_STUDY_DESIGN.md`, Section 2 ("Approach B — Dependency-aware comparison").

The design establishes:
- `src/stepfork/dependency/compare.py` (`compare_traces_dependency_aware`) is the **source of truth** for Approach B
- `research/benchmark/v2/oracle.py` (`decide_dependency_aware`) is an independent re-implementation used only as a cross-check
- Divergence is investigated but does not override the source of truth

**Assessment:** F6 is resolved. The authoritative implementation is clearly specified.

---

### F7 — MINOR — Statistical analysis treats repeat runs as independent sample

**Original problem:** N=5 repeat executions proposed for Fisher's exact test and Wilson CIs, but deterministic runs provide zero variance.

**Resolution status: RESOLVED**

**Evidence:** `research/experiments/VARIANT_STUDY_DESIGN.md`, Section 5 ("Statistical analysis").

The design clarifies:
- One verdict per experimental unit (24 units: 8 scenarios × 3 approaches)
- N=5 repeat executions measure **stability only** — not independent sample size
- If all 5 runs produce identical verdicts, the unit contributes one verdict
- Fisher's exact test and Wilson CIs based on 24 units
- Stability reported separately as descriptive metric

**Assessment:** F7 is resolved. Statistical units and sample-size assumptions are valid.

---

### F8 — MINOR — Reproducibility references wrong commit

**Original problem:** Section 7 referenced commit `2313dc5` where naive comparator and scenarios don't exist.

**Resolution status: PARTIALLY RESOLVED**

**Evidence:** `research/experiments/VARIANT_STUDY_DESIGN.md`, Section 8 ("Reproducibility instructions").

The design states: "Fix commit SHA: the commit containing the experiment code (naive comparator, runner script, scenario definitions) — not `2313dc5` where these files do not exist."

**However:** The experiment code (naive comparator, runner script, scenario definitions) does not exist yet. There is no actual commit that contains them. The reproducibility instruction references a future, non-existent commit state.

**Required corrective action:** Once the experiment files are created and committed, update Section 8 with the actual commit SHA. Until then, the reproducibility claim is aspirational.

**Assessment:** F8 is partially resolved. The design acknowledges the issue but cannot point to an actual reproducible code state until the experiment files exist.

---

### F9 — MINOR — No tool/resource mapping for C2/C3, C4/C5

**Original problem:** Variant categories did not specify which tools, arguments, keys, or resources to use.

**Resolution status: RESOLVED**

**Evidence:** `research/experiments/VARIANT_STUDY_DESIGN.md`, Section 3 ("Concrete scenarios").

Tool/resource mappings are explicitly specified:
- C2: `write_file(path="/f")` (writes `files:/f`) + `read_customer()` (reads `customers`) — disjoint
- C3: `write_account(account_id="A1")` (writes `accounts:A1`) + `read_account(account_id="A1")` (reads `accounts:A1`) — shared
- C4: `ledger_write(key="K1")` ×2 — idempotent=True
- C5: `send_email(message="welcome")` ×2 — idempotent=False, external_side_effect=True

Each scenario includes exact baseline/candidate calls, effect declarations, expected external-state changes, and expected verdicts per approach.

**Assessment:** F9 is resolved. Scenarios are fully specified with tools, resources, and effect declarations.

---

### F10 — MINOR — "Common-mode effect contract" mischaracterized

**Original problem:** Section 6 listed "Common-mode effect contract" as a threat, mischaracterizing unequal information as common-mode dependency.

**Resolution status: RESOLVED**

**Evidence:** `research/experiments/VARIANT_STUDY_DESIGN.md`, Section 7 ("Threats to validity").

The threat table now lists "Unequal information across approaches" (Critical severity) instead of "Common-mode effect contract." The terminology is corrected throughout.

**Assessment:** F10 is resolved.

---

### F11 — MINOR — Research question unscoped

**Original problem:** Primary research question did not scope to synchronous tool-call traces, risking overgeneralization.

**Resolution status: RESOLVED**

**Evidence:** `research/experiments/VARIANT_STUDY_DESIGN.md`, Section 0 ("Scope and framing") and Section 1.

Section 0 states: "This experiment is scoped to synchronous tool-call traces only. It does not cover LLM calls, concurrency/async, streaming, or real external state. All conclusions are limited to this scope."

Section 1 primary research question explicitly references "synchronous tool-call traces."

**Assessment:** F11 is resolved.

---

## Additional finding from second review

### F12 — MINOR — Internal contradiction in C3 expected_verdict_C

**File:** `research/experiments/VARIANT_STUDY_DESIGN.md`, Section 3 (C3 scenario detail, lines 150-162) and summary table (line 220).

**Explanation:** The C3 scenario detail states `expected_verdict_C: FAIL` but the accompanying commentary concludes C would `PASS` (same multiset, `require_sequence=False`, `payload_sensitive=True`). The summary table also says `PASS (FN for C)`. This is an internal contradiction that would cause confusion during implementation and evaluation.

**Required corrective action:** Change C3's `expected_verdict_C` from `FAIL` to `PASS` to match C's actual specified behavior.

**Severity:** MINOR (affects one scenario's expected label, not the overall design)

**Blocks execution:** Yes — the contradiction would cause incorrect labeling of C3 results.

---

## P3/P4 operational sufficiency

**P3 (Pre-registered expected labels):** The design references `research/experiments/VARIANT_STUDY_PREREGISTRATION.md` but this document does not exist. The readiness document correctly marks P3 as Pending. The pre-registration document must be created before execution.

**P4 (Third-party review of labels):** The design states a third party reviews pre-registered labels for reasonableness. No third party has been identified or engaged. The readiness document correctly marks P4 as Pending. The "reasonableness" standard (not correctness) is explicitly acknowledged as a limitation, which is appropriate.

**Assessment:** P3 and P4 are operationally sufficient as procedures but have not been executed. The readiness document correctly maintains NO-GO until P2-P6 are complete.

---

## Conditions for APPROVE WITH CONDITIONS

The following must be corrected before the design is considered fully execution-ready:

1. **Fix C3's `expected_verdict_C`** from `FAIL` to `PASS` (Section 3, C3 scenario detail) — matches C's actual behavior and the summary table.

2. **Remove embedded expected verdicts from Section 3** or clearly mark them as preliminary — move expected labels exclusively to `VARIANT_STUDY_PREREGISTRATION.md` to preserve the independence claim.

3. **Clarify FP rate treatment of UFP** (Section 5) — either include UFP in the FP rate denominator or explicitly state H1 uses FP rate excluding UFP with over-conservative rate as co-primary.

4. **Update reproducibility commit SHA** (Section 8) — once experiment files are created and committed, replace "the commit containing the experiment code" with the actual SHA.

5. **Complete P2-P6** (per `VARIANT_STUDY_READINESS.md`) — peer review, pre-registration, third-party review, runner script, naive comparator, separate results directory.

---

## Decision: APPROVE WITH CONDITIONS

The remediated design substantially addresses all 11 findings from the first review. F1, F4, F6, F7, F9, F10, and F11 are fully resolved. F2, F3, F5, and F8 are partially resolved with residual issues that are correctable without redesign. The internal contradiction in C3 (F12) must be fixed.

The design is not yet ready for experiment execution — P2 (peer review), P3 (pre-registration), and P4 (third-party review) remain outstanding, as correctly noted in the readiness document. The NO-GO status in the readiness document is appropriate and should be maintained until conditions 1-5 above and P2-P6 are complete.

**No experiment execution is authorized until all conditions are resolved and the design is re-reviewed.**
