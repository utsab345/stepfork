# Variant Study Remediation — Findings F1-F12

**Purpose:** Document each finding from `research/experiments/VARIANT_STUDY_SECOND_REVIEW.md` and its resolution in `research/experiments/VARIANT_STUDY_DESIGN.md`.
**Status:** Remediation record — design remediation only, no experiment execution.

---

## Finding F1 — CRITICAL — Unequal information across approaches

**Original problem:**
Approach B (dependency-aware) receives effect declarations; Approaches A (strict replay) and C (naive output-only) do not, creating information asymmetry that confounds the comparison.

**Resolution status: RESOLVED**

**Resolution in design document:**
Section 0 ("Scope and framing") and Section 2 ("Approaches compared — information model") define two distinct comparison arms:

| Arm | Purpose | Information model |
|---|---|---|
| Algorithmic (primary) | Is the dependency-aware algorithm itself better? | All three approaches receive identical effect declarations per tool |
| Practical (secondary) | How does Stepfork's deployed config perform? | B receives effect declarations; A and C receive none |

Section 2's information model table explicitly states:
- A: Effect declarations = None
- B: Effect declarations = "Identical set for all approaches"
- C: Effect declarations = None

**Verification:** The algorithmic comparison (H1-H4) operates under equal information. The practical comparison (H5) is explicitly labeled descriptive only.

**Blocks execution:** Was critical; now resolved. No longer blocks.

---

## Finding F2 — CRITICAL — No concrete scenarios

**Original problem:**
Variant categories C1-C8 were abstract prose descriptions with no concrete call sequences, tools, resources, keys, or effect declarations.

**Resolution status: RESOLVED**

**Resolution in design document:**
Section 3 ("Experimental units — concrete scenarios") specifies 8 concrete scenarios (C1-C8), each with:
- Exact baseline and candidate call lists (tool name + args)
- Exact effect declarations per tool (following the contract in `research/benchmark/v2/effects.py:19-68`)
- Expected external-state changes
- Expected verdicts moved exclusively to pre-registration artifact (F3 resolution)

Tool/resource mappings:
- C2: `write_file(path="/f")` (writes `files:/f`) + `read_customer()` (reads `customers`) — disjoint
- C3: `write_account(account_id="A1")` (writes `accounts:A1`) + `read_account(account_id="A1")` (reads `accounts:A1`) — shared
- C4: `ledger_write(key="K1")` ×2 — idempotent=True
- C5: `send_email(message="welcome")` ×2 — idempotent=False, external_side_effect=True

**Blocks execution:** Was critical; now resolved. No longer blocks.

---

## Finding F3 — MAJOR — Expected labels are implementer assertions

**Original problem:**
Expected outcomes were implementer predictions without independent verification or pre-registration. Embedded expected verdicts in Section 3 undermined independence claim.

**Resolution status: PARTIALLY RESOLVED**

**Resolution in design document:**
Section 4 ("Independent labeling protocol") establishes:
1. Labels assigned by experimenter before execution, based on semantic reasoning (not from comparator outputs)
2. Labels NOT derived from production comparator output, oracle decisions, or Stepfork runtime behavior
3. Expected labels recorded in `research/experiments/VARIANT_STUDY_PREREGISTRATION.md` before execution
4. Third-party review of pre-registered labels for reasonableness
5. No claim of independent label validation

**Remaining work:**
- All `expected_verdict_A/B/C` lines removed from Section 3 scenarios (F12 correction)
- Expected verdict columns removed from Section 3 summary table
- `VARIANT_STUDY_PREREGISTRATION.md` does not yet exist — must be created before execution
- Third-party reviewer not yet identified

**Blocks execution:** Was major; partially resolved. Execution still requires pre-registration (P3) and third-party review (P4) per readiness document.

---

## Finding F4 — MAJOR — Approach C not precisely defined

**Original problem:**
Approach C (naive output-only) was described as "~20 lines" without specifying the `decide_output_only` configuration.

**Resolution status: RESOLVED**

**Resolution in design document:**
Section 2 ("Approach C — Naive output-only comparison") explicitly specifies:
- `require_sequence=False`
- `payload_sensitive=True`
- `required_counts=None` (counts derived from baseline)

This maps to `research/benchmark/v2/oracle.py:48-75` `decide_output_only` semantics, implemented as a test-only reference (~20 lines).

**Blocks execution:** Was major; now resolved. No longer blocks.

---

## Finding F5 — MAJOR — Benign UNCERTAIN excluded from FP analysis

**Original problem:**
False-positive rate (`FP / (FP + TN)`) excluded UNCERTAIN-on-BENIGN outcomes, allowing over-conservatism to disappear from H1 analysis.

**Resolution status: RESOLVED**

**Resolution in design document:**
Section 5 ("Metrics and statistical analysis") establishes:
- **Conventional false-positive rate:** `FP / (FP + TN)` on BENIGN variants (UNCERTAIN excluded from denominator)
- **Conservative error rate:** `UFP / (FP + TN + UFP)` on BENIGN variants (UNCERTAIN-on-BENIGN counted as error)
- **FP-or-conservative rate:** `(FP + UFP) / (FP + TN + UFP)` on BENIGN variants
- Conventional false-positive rate and conservative error rate are **co-primary metrics** on BENIGN variants
- UNCERTAIN treatment is explicit in every metric formula's denominator column

**Blocks execution:** Was major; now resolved. No longer blocks.

---

## Finding F6 — MAJOR — Two dependency-aware implementations

**Original problem:**
Production `compare.py` and oracle `oracle.py` both implement dependency-aware comparison with no source of truth specified.

**Resolution status: RESOLVED**

**Resolution in design document:**
Section 2 ("Approach B — Dependency-aware comparison") establishes:
- `src/stepfork/dependency/compare.py` (`compare_traces_dependency_aware`) is the **source of truth** for Approach B
- `research/benchmark/v2/oracle.py` (`decide_dependency_aware`) is an independent re-implementation used only as a cross-check
- Divergence is investigated but does not override the source of truth

**Blocks execution:** Was major; now resolved. No longer blocks.

---

## Finding F7 — MINOR — Statistical analysis treats repeat runs as independent sample

**Original problem:**
N=5 repeat executions proposed for Fisher's exact test and Wilson CIs, but deterministic runs provide zero variance.

**Resolution status: RESOLVED**

**Resolution in design document:**
Section 5 ("Statistical analysis") clarifies:
- One verdict per experimental unit (24 units: 8 scenarios × 3 approaches)
- N=5 repeat executions measure **stability only** — not independent sample size
- If all 5 runs produce identical verdicts, the unit contributes one verdict
- Fisher's exact test and Wilson CIs based on 24 units
- Stability reported separately as descriptive metric

**Blocks execution:** Was minor; now resolved. No longer blocks.

---

## Finding F8 — MINOR — Reproducibility references wrong commit

**Original problem:**
Section 7 referenced commit `2313dc5` where naive comparator and scenarios don't exist.

**Resolution status: PARTIALLY RESOLVED**

**Resolution in design document:**
Section 8 ("Reproducibility instructions") states:
- Fix commit SHA: **pending** — reproducibility commit identification is pending until an actual commit containing the experiment artifacts (naive comparator, runner script, scenario definitions) exists
- Do not reference `2313dc5`, where these files do not exist

**Remaining work:**
- Experiment files (`run_variant_study.py`, `test_naive_comparator.py`, scenario definitions) do not yet exist
- No commit SHA can be provided until these files are created and committed

**Blocks execution:** Was minor; partially resolved. The design honestly acknowledges the pending state.

---

## Finding F9 — MINOR — No tool/resource mapping for C2/C3, C4/C5

**Original problem:**
Variant categories did not specify which tools, arguments, keys, or resources to use.

**Resolution status: RESOLVED**

**Resolution in design document:**
Section 3 provides exact tool/resource mappings:
- C2: `write_file(path="/f")` (writes `files:/f`) + `read_customer()` (reads `customers`) — disjoint
- C3: `write_account(account_id="A1")` (writes `accounts:A1`) + `read_account(account_id="A1")` (reads `accounts:A1`) — shared
- C4: `ledger_write(key="K1")` ×2 — idempotent=True
- C5: `send_email(message="welcome")` ×2 — idempotent=False, external_side_effect=True

Each scenario includes exact baseline/candidate calls, effect declarations, expected external-state changes.

**Blocks execution:** Was minor; now resolved. No longer blocks.

---

## Finding F10 — MINOR — "Common-mode effect contract" mischaracterized

**Original problem:**
Section 6 listed "Common-mode effect contract" as a threat, mischaracterizing unequal information as common-mode dependency.

**Resolution status: RESOLVED**

**Resolution in design document:**
Section 7 ("Threats to validity") lists "Unequal information across approaches" (Critical severity) instead of "Common-mode effect contract." The terminology is corrected throughout.

**Blocks execution:** Was minor; now resolved. No longer blocks.

---

## Finding F11 — MINOR — Research question unscoped

**Original problem:**
Primary research question did not scope to synchronous tool-call traces, risking overgeneralization.

**Resolution status: RESOLVED**

**Resolution in design document:**
Section 0 ("Scope and framing") states: "This experiment is scoped to synchronous tool-call traces only. It does not cover LLM calls, concurrency/async, streaming, or real external state. All conclusions are limited to this scope."

Section 1 primary research question explicitly references "synchronous tool-call traces."

**Blocks execution:** Was minor; now resolved. No longer blocks.

---

## Finding F12 — MINOR — Internal contradiction in C3 expected_verdict_C

**Original problem (from second review):**
C3 scenario detail stated `expected_verdict_C: FAIL` but the commentary concluded C would `PASS` (same multiset, `require_sequence=False`, `payload_sensitive=True`). The summary table also said `PASS`. Internal contradiction.

**Resolution status: RESOLVED**

**Resolution in design document:**
- All `expected_verdict_A/B/C` lines removed from Section 3 scenarios (F3 resolution)
- Expected verdict columns removed from Section 3 summary table
- C3 scenario now includes an explicit "Approach behavior under specified semantics" subsection that correctly states Approach C returns PASS on C3 (consistent with `payload_sensitive=True`, `require_sequence=False`, identical multiset)
- Expected verdicts are recorded exclusively in the pre-registration artifact

**Blocks execution:** Was minor; now resolved. No longer blocks.

---

## Remediation summary

| Finding | Original Severity | Section remediated | Resolution status |
|---|---|---|---|
| F1 | CRITICAL | Section 0, Section 2 | Two-arm information model; equal info in algorithmic arm |
| F2 | CRITICAL | Section 3 | 8 concrete scenarios with exact calls, tools, resources, effects |
| F3 | MAJOR | Section 3, Section 4 | Independent labeling protocol; expected verdicts removed from Section 3; pre-registration artifact required |
| F4 | MAJOR | Section 2 | All three `decide_output_only` parameters specified |
| F5 | MAJOR | Section 5 | Conservative error rate as co-primary metric; FP-or-conservative rate; explicit denominators |
| F6 | MAJOR | Section 2 | Production `compare.py` is source of truth; oracle is cross-check |
| F7 | MINOR | Section 5 | N=5 = stability only; inferential stats on 24 units |
| F8 | MINOR | Section 8 | Commit identification marked pending until artifacts exist |
| F9 | MINOR | Section 3 | Tool/resource mappings for C2-C5 |
| F10 | MINOR | Section 7 | "Unequal information" replaces "common-mode effect contract" |
| F11 | MINOR | Sections 0, 1, 5 | Scoped to synchronous tool-call traces |
| F12 | MINOR | Section 3 | C3 contradiction fixed; all expected verdicts removed from Section 3 |

**No experiment execution is authorized until:**
1. This remediated design is peer-reviewed by a non-implementer (P2)
2. Expected labels are pre-registered and third-party-reviewed (P3, P4)
3. The experiment script and naive comparator are created (P5, P6)
4. Results output directory is separated (P10)

**No production source code was modified. No historical results or labels were changed. No experiment was executed.**
