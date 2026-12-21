# Final Experiment Readiness Audit — Stepfork Controlled Variant Study

**Decision:** NO-GO for experiment execution.
**Audit only.** The C1-C8 experiment was not executed. No results generated. No preregistered labels or scenarios modified. No production source modified. No commit or push performed during this audit.

**Auditor notice:** This readiness audit is an implementer/agent consolidation of existing evidence. It is **not** independent third-party review and cannot satisfy P2 or P4.

---

## 1. Gate-by-gate evidence verification

| # | Prerequisite | Status | Evidence | Verified by this audit |
|---|---|---|---|---|
| P1 | Remediated design document complete | Complete | `research/experiments/VARIANT_STUDY_DESIGN.md` addresses F1-F12 | Design file present |
| P2 | Independent design review by non-implementer | **NOT MET** | `VARIANT_STUDY_FINAL_REVIEW.md` admits self-review throughout (lines 77-82) and REJECTs. No independent reviewer identity, attestation, or signature exists. All review-chain documents (design, remediation, peer, second review, final review) authored by the implementer. | Read final review in full |
| P3 | Pre-registered expected labels (8 scenarios × 3 approaches) | Complete | `VARIANT_STUDY_PREREGISTRATION.md` v1.0, SHA-256 `26b63b72b0ed703c983cd097792dd301423de8e81c3064e526b4a9f34ca0172b`, labels established before execution | SHA verified against file |
| P3a | Label independence audit | Complete | Preregistration Sections 0 & 5.4; no comparator/oracle/benchmark executed; C8/B precedence-dependent label flagged | Read preregistration |
| P4-pkg | P4 label-review package prepared | Complete | `P4_INDEPENDENT_LABEL_REVIEW_PACKAGE.md` (SHA-256 `c90560acbe73199648027c6561823b4df75b844653e348cc10117ed77eec8404`); author-prepared, blank templates | Read package |
| P4 | Independent third-party label review + signature | **NOT MET** | `research/experiments/P4_INDEPENDENT_LABEL_REVIEW.md` does not exist. Section 12 24-cell template entirely blank (`____` in Classification/Rationale/Confidence for all 24 cells). Section 12.4 summary table blank (`____ / 24`). Section 13 Signature/Date blank (`______________`). No disposition selected. Zero of 24 cells have independent dispositions or rationales. | Confirmed file absent; read package templates |
| P5 | Re-runnable experiment script | Remediated — not executed | `run_variant_study.py` remediated: conformance field added, §7.2 retry semantics (3 attempts), per-run conformance restored, expected labels parsed from prereg Section 3.4 with integrity checks. `test_run_variant_study.py`: 12 tests pass. | Read code; ran tests |
| P6 | Naive output-only comparator reference | Complete — 20/20 tests pass | `test_naive_comparator.py` semantics match prereg §3.3 (`require_sequence=False`, `payload_sensitive=True`, `required_counts=None`) | Ran tests |
| P7 | Environment pinned | Complete | Python 3.12.14, uv.lock present | Environment check |
| P8 | Historical artifacts backed up | Complete | Hashes verified in `POST_MERGE_VERIFICATION.md` | Readiness reference |
| P9 | No production source modifications | Complete | `git status --short src/stepfork` empty | Verified |
| P10 | Separate results directory | Complete — empty | `research/experiments/variant_study_results/` contains only `.gitkeep`; no results/summary/manifest | Verified |
| P11 | Reproducibility commit | **Freeze invalidated by uncommitted changes** | Commit `ac0ff35` (HEAD) does not include P5 remediation (`run_variant_study.py` modified), runner tests (`test_run_variant_study.py` untracked), P5 technical audit (`P5_FINAL_TECHNICAL_AUDIT.md` untracked), or readiness updates. Dirty-tree count: 103. No push. | `git status` inspected |

---

## 2. P2 independent review — actual contents

**File:** `research/experiments/VARIANT_STUDY_FINAL_REVIEW.md`

**Reviewer independence declaration:** The document itself states on line 3 "Reviewer role: Skeptical external technical reviewer," but lines 77-82 explicitly contradict this:

> "The review chain is: 1. `VARIANT_STUDY_DESIGN.md` — authored by the implementer ... 5. This document — authored by the implementer (self-review). Every document in the review chain was written by the same person who implemented the system. There is **no point at which an independent, non-implementing reviewer examined the design**."

**Dispositions / signatures:** None. The document is a self-authored REJECT, not an independent sign-off. It correctly concludes P2 is not met.

**Coverage:** F1-F12 all marked RESOLVED, but the deciding issue (independence) is unmet.

**Verdict: P2 NOT met.** No independent, non-implementing reviewer has examined or signed the design. This cannot be fabricated by the implementation author.

---

## 3. P4 independent label review — actual contents

**Requested file:** `research/experiments/P4_INDEPENDENT_LABEL_REVIEW.md` — **does not exist.**

**Available file:** `research/experiments/P4_INDEPENDENT_LABEL_REVIEW_PACKAGE.md` (author-prepared package, not a review).

**24-cell template (Section 12.2, lines 639-662):** Every cell blank:

| Cell | Classification | Rationale/ambiguity | Confidence |
|---|---|---|---|
| C1-A through C8-C | `____` | `____` | `____` |

All 24 cells (C1-A, C1-B, C1-C, C2-A, C2-B, C2-C, C3-A, C3-B, C3-C, C4-A, C4-B, C4-C, C5-A, C5-B, C5-C, C6-A, C6-B, C6-C, C7-A, C7-B, C7-C, C8-A, C8-B, C8-C) have **no independent disposition and no rationale.**

**Section 12.4 reviewer summary table (lines 691-702):** All fields `____` — including "Cells reviewed: ____ / 24" and all disposition counts.

**Section 13 declaration and disposition (lines 706-729):** The independence declaration template is present but unsigned — "Signature: ______________________ Date: ______________" (line 724). No disposition option selected.

**Verdict: P4 NOT met.** Zero of 24 cells have explicit dispositions or rationales. No independence declaration is signed. No reviewer identity exists. The package is author-prepared and explicitly states it is not independent review. This cannot be fabricated by the implementation author.

---

## 4. P5 final technical audit and 32 tests

**Audit file:** `research/experiments/P5_FINAL_TECHNICAL_AUDIT.md` — documents all four remediated defects and verification.

**Test results:** `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONPATH=src:. python3 -m pytest research/experiments/test_run_variant_study.py research/experiments/test_naive_comparator.py -q` → **32 passed** (12 runner + 20 naive comparator).

**P5 defects remediated:**
1. `RepetitionResult` conformance field added — fixes fatal TypeError at `_run_repetition`
2. §7.2 retry semantics implemented — 3 attempts (1 + RETRIES=2), InfrastructureError retried, exhaustion → error unit
3. Per-run conformance restored — serialized in every repetition row and unit summary
4. Expected labels parsed from prereg Section 3.4 (not hardcoded) — integrity-checked, duplicate-cell detection, fail-closed on mismatch; no labels altered

**Verdict: P5 technically remediated and unit-tested, but the experiment remains unauthorized and unexecuted.**

---

## 5. P6 naive comparator tests

**File:** `research/experiments/test_naive_comparator.py`

**Results:** 20 passed.

**Semantics:** Matches prereg §3.3 — `decide_output_only(..., require_sequence=False, payload_sensitive=True, required_counts=None)` on `(tool,args)` multisets.

**Coverage gaps documented:** empty tool name untested; bool/int, 1 vs 1.0, dict key order, tuple args, NaN/Infinity, case sensitivity untested. "Output-only" is a misnomer (runtime outputs ignored by design).

**Verdict: P6 complete for naive comparator reference; 20/20 tests pass.**

---

## 6. P11 reproducibility — freeze validity

**Latest commit:** `ac0ff3529cf24025e4e1caa39b5c277d281dce30` on `main`

**Uncommitted changes that invalidate the freeze:**

| File | Status | Impact on reproducibility |
|---|---|---|
| `research/experiments/run_variant_study.py` | Modified (uncommitted) | P5 remediation not in committed state |
| `research/experiments/VARIANT_STUDY_READINESS.md` | Modified (uncommitted) | Readiness status not in committed state |
| `VARIANT_STUDY_IMPLEMENTATION_REPORT.md` | Modified (uncommitted) | Implementation report not in committed state |
| `research/experiments/test_run_variant_study.py` | Untracked | P5 runner tests not committed |
| `research/experiments/P5_FINAL_TECHNICAL_AUDIT.md` | Untracked | P5 technical audit not committed |

**Consequence:** A clean checkout of `ac0ff35` would NOT contain the remediated runner, its tests, or the technical audit. The P11 freeze is invalid until these changes are committed with explicit pathspecs (excluding unrelated working-tree modifications).

**Verdict: P11 commit exists but freeze is invalidated by uncommitted changes.**

---

## 7. Preregistration SHA-256

**File:** `research/experiments/VARIANT_STUDY_PREREGISTRATION.md`

**Computed:** `26b63b72b0ed703c983cd097792dd301423de8e81c3064e526b4a9f34ca0172b`

**Recorded:** `26b63b72b0ed703c983cd097792dd301423de8e81c3064e526b4a9f34ca0172b` (runner constant `PREREGISTRATION_SHA256`, readiness doc, preregistration Appendix B)

**Match:** Confirmed. No preregistered labels or scenarios modified.

**Verdict: Preregistration integrity intact.**

---

## 8. Results directory

**Path:** `research/experiments/variant_study_results/`

**Contents:** `.gitkeep` only. No `raw/results.jsonl`, `raw/summary.json`, or `manifest.json`.

**Verdict: No experimental results exist; directory is empty of results.**

---

## 9. Production / historical integrity

- `git status --short src/stepfork` → empty (no production changes)
- `git status --short research/experiments/results/` → no tracked modifications (historical artifacts untouched)
- No preregistered labels or scenarios changed

**Verdict: No production or historical benchmark changes.**

---

## 10. Final decision

### P5 Technical Readiness: GO (remediated, unit-tested)
All four P5 defects are resolved and covered by 12 runner tests (32 total with naive comparator). The runner compiles, parses expected labels from the preregistration with integrity checks, implements §7.2 retry semantics, records per-run conformance, and fail-closes on errors.

### Overall Experiment Readiness: **NO-GO**

The experiment is **not authorized** and has **not been run**. The following independent-review prerequisites — which the implementation author cannot supply — remain outstanding:

| Blocker | Required evidence | Who must provide it |
|---|---|---|
| **P2** — Independent design review | Genuine non-implementing reviewer to examine `VARIANT_STUDY_DESIGN.md`, provide identity, attestation, and dated signature | Independent reviewer (not the implementer) |
| **P4** — Independent label review | `P4_INDEPENDENT_LABEL_REVIEW.md` with all 24 cells dispositioned (Classification + Rationale/ambiguity + Confidence), Section 12.4 summary completed, Section 13 independence declaration signed and dated | Independent reviewer (not the author of design/remediation/preregistration/prior reviews) |
| **P11** — Valid reproducibility freeze | Re-commit the remediated runner, runner tests, technical audit, and readiness updates with explicit pathspecs; exclude unrelated working-tree changes | Implementation author (administrative, after P5 finalization) |

**Path to overall GO:**
1. Complete P2 with a genuinely independent design reviewer (identity/attestation/signature).
2. Complete P4 with a genuinely independent label reviewer (all 24-cell dispositions, signed declaration).
3. Re-commit P11 to include the P5-remediated runner, tests, and audit, restoring a valid freeze.
4. Re-assess and issue a fresh GO/NO-GO.
5. Obtain separate experiment execution authorization.

**No third-party approval is claimed and none is fabricated. The experiment remains NO-GO until P2 and P4 are independently satisfied.**