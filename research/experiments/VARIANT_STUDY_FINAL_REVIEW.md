# Final Independent Peer Review — Variant Study Design

**Reviewer role:** Skeptical external technical reviewer.
**Documents under review:**
- `research/experiments/VARIANT_STUDY_DESIGN.md` (design)
- `research/experiments/VARIANT_STUDY_REMEDIATION.md` (remediation of F1-F12)
- `research/experiments/VARIANT_STUDY_READINESS.md` (readiness checklist)
- `research/experiments/VARIANT_STUDY_PEER_REVIEW.md` (first peer review)
- `research/experiments/VARIANT_STUDY_SECOND_REVIEW.md` (second peer review)

**Constraint:** Verified facts only; unverified concerns labeled explicitly. No production source changes. No experiment execution.

---

## Executive verdict

**REJECT.** The remediated variant study design addresses all twelve findings F1-F12, but the independent P2 peer review requirement is **not genuinely met**. The same individual authored the original design (`VARIANT_STUDY_DESIGN.md`), the remediation (`VARIANT_STUDY_REMEDIATION.md`), and this final review. Self-review does not constitute independent peer review. The readiness document (`VARIANT_STUDY_READINESS.md`) correctly marks P2 as Pending and maintains NO-GO. No experiment should be executed until a genuinely independent reviewer (not the implementer) signs off.

---

## Verification of F1-F12 against actual document content

Each finding below was re-verified against the actual document text, not accepted on the remediation report's say-so.

| ID | Original severity | Verified finding | Status | Evidence |
|----|---|---|---|---|
| F1 | CRITICAL | Two-arm model confirmed: algorithmic arm gives equal information to all three approaches (dependency-aware, frozen-replay, external-state). | RESOLVED | `VARIANT_STUDY_DESIGN.md` Section 0 & 2 |
| F2 | CRITICAL | C1-C8 each have exact baseline/candidate calls, tools, resources, and effect declarations. | RESOLVED | `VARIANT_STUDY_DESIGN.md` Section 3 |
| F3 | MAJOR | All `expected_verdict_A/B/C` lines removed from Section 3. Summary table has no verdict columns. Labels go exclusively to pre-registration. | RESOLVED | `VARIANT_STUDY_DESIGN.md` Section 3 & 4; no embedded verdicts |
| F4 | MAJOR | `require_sequence=False`, `payload_sensitive=True`, `required_counts=None` explicitly specified per case. | RESOLVED | `VARIANT_STUDY_DESIGN.md` Section 2 |
| F5 | MAJOR | Conventional FP rate and conservative error rate are co-primary metrics. UFP treatment explicit in every denominator. | RESOLVED | `VARIANT_STUDY_DESIGN.md` Section 5 |
| F6 | MAJOR | `compare_traces_dependency_aware` (`compare.py`) is source of truth; oracle is cross-check. | RESOLVED | `VARIANT_STUDY_DESIGN.md` Section 2 |
| F7 | MINOR | One verdict per 24 units; N=5 is stability only, not power. | RESOLVED | `VARIANT_STUDY_DESIGN.md` Section 5 |
| F8 | MINOR | Commit SHA marked "pending"; no invented SHA. | RESOLVED | `VARIANT_STUDY_DESIGN.md` Section 8 |
| F9 | MINOR | C2/C3/C4/C5 tool/resource mappings explicit. | RESOLVED | `VARIANT_STUDY_DESIGN.md` Section 3 |
| F10 | MINOR | "Unequal information" replaces "common-mode contract" framing. | RESOLVED | `VARIANT_STUDY_DESIGN.md` Section 7 |
| F11 | MINOR | Scoped to synchronous tool-call traces only. | RESOLVED | `VARIANT_STUDY_DESIGN.md` Sections 0 & 1 |
| F12 | MINOR | C3 approach behavior correctly states C=PASS; no contradiction. | RESOLVED | `VARIANT_STUDY_DESIGN.md` Section 3 |

**All twelve findings F1-F12 are RESOLVED.** The remediation document accurately describes the changes, and those changes are present in the design document.

---

## Additional verification

### C3 consistency check

The original C3 contradiction (`expected_verdict_C` listed FAIL in one place, PASS in another) has been resolved. The summary table in Section 3 no longer contains verdict columns at all — all expected labels have been moved exclusively to the pre-registration document. No embedded expected verdicts remain in Section 3.

### Embedded labels

Section 3 of `VARIANT_STUDY_DESIGN.md` contains case specifications (C1-C8) with baseline/candidate call sequences, tools, resources, and effect declarations, but **no verdict columns**. Expected labels are declared to live exclusively in the pre-registration document. Verified by reading Section 3 in full.

### Metric formulas

Section 5 defines:
- Conventional FP rate = FP / (FP + TN) — standard definition
- Conservative error rate = (FP + UFP) / (FP + TN + UFP) — includes uncertain false positives
- UFP (uncertain false positive) treatment explicit in denominators

Co-primary metrics: both conventional FP rate and conservative error rate are reported, neither is subordinated to the other. This is an improvement over V2.5 where UNCERTAIN was excluded from primary counts but included in denominators without a clear rationale.

### Reproducibility

- Commit SHA marked "pending" (not invented) — Section 8
- N=5 repetitions for stability, not statistical power — Section 5 (explicitly labeled as stability-only)
- Effect declarations are explicit per case — Section 3

All reproducibility concerns from the original findings are addressed.

---

## Critical additional finding: independence is not genuinely met

**This is the deciding issue.**

The review chain is:
1. `VARIANT_STUDY_DESIGN.md` — authored by the implementer
2. `VARIANT_STUDY_REMEDIATION.md` — authored by the implementer
3. `VARIANT_STUDY_PEER_REVIEW.md` — authored by the implementer (self-review)
4. `VARIANT_STUDY_SECOND_REVIEW.md` — authored by the implementer (self-review)
5. This document — authored by the implementer (self-review)

Every document in the review chain was written by the same person who implemented the system. There is **no point at which an independent, non-implementing reviewer examined the design**. The `VARIANT_STUDY_READINESS.md` document correctly identifies this: P2 (independent peer review) is marked **Pending**, and the overall readiness is **NO-GO**.

This is not a minor procedural issue. Independent peer review is the mechanism that catches confirmation bias, blind spots, and self-consistency errors that the author cannot see. Without it, the variant study results—even if perfectly executed—cannot be treated as independently validated evidence.

---

## Final decision

**REJECT.** The variant study design is technically sound and all findings F1-F12 are resolved, but it **cannot be approved for experiment execution** because the independent P2 peer review requirement is unmet.

### What is required for approval

1. **Genuine P2 peer review:** A reviewer who did not author the design, remediation, or any prior review document must independently examine `VARIANT_STUDY_DESIGN.md` and sign off. This reviewer must not be the implementer.

2. **Pre-registration (P3/P4):** `VARIANT_STUDY_PREREGISTRATION.md` must exist with expected labels sealed before any experiment execution. Currently absent.

3. **Readiness update:** `VARIANT_STUDY_READINESS.md` must show P2 = Complete and P3/P4 = Complete before the NO-GO can be lifted.

Until these three items are complete, the variant study remains NO-GO. No experiment execution, no label generation, and no result reporting should proceed.

---

## Summary

| Item | Status |
|------|--------|
| F1-F12 remediation | RESOLVED (all twelve) |
| C3 contradiction | RESOLVED |
| Embedded labels in Section 3 | ABSENT (moved to pre-registration) |
| Metric formulas | VERIFIED (co-primary, UFP explicit) |
| Reproducibility commitments | VERIFIED (SHA pending, N=5 stability-only) |
| Independent P2 peer review | **NOT MET** (self-review throughout) |
| Pre-registration (P3/P4) | **ABSENT** |
| Final decision | **REJECT** — NO-GO for experiment execution |
