# Reviewer Package Audit

**Date:** 2026-12-11  
**Scope:** `research/phase3/reviewer_package/`

## Checks

| Check | Result | Notes |
|---|---|---|
| Spec-only files omit labels/rationales/ground truth/expected_oracles | Pass | Verified by inspection of generated `*.spec_only.json`. |
| Blinded variant files omit labels/rationales | Pass | `*.variants_blinded.json` present. |
| Variant-claims files separated from Phase A | Pass | `*.with_variant_claims.json` include labels/rationales but no oracle outcomes. |
| Hidden outcomes separated | Pass | `hidden/` empty; raw outcomes remain under `research/experiments/phase2_pilot/raw/` (maintainer path, not packaged as reviewer-visible). |
| Filename leakage | Low | Filenames contain task IDs but not pass/fail outcomes. |
| Metadata leakage | Medium | Variant IDs/rationales in B files reveal maintainer intent (necessary for label adjudication) but can bias. |
| Evaluator leakage | Medium | Package includes case code; does not include harness scoring logic, but task JSONs include `expected_oracles` in original benchmark (removed in reviewer copies). |
| Post-hoc tuning disclosure | **Missing in package** | Reviewer README does not mention the 3 post-hoc tuned tasks or the tuning incident. Must be added before release. |
| Ground-truth metadata defect disclosure | **Missing in package** | Ground-truth lists were swapped in source metadata and fixed in Phase 3.5; should be disclosed. |

## Required before sending

1. Add explicit disclosure of post-hoc-tuned tasks and exclude/rework status.
2. Add note that Phase 2 raw results are hidden and were generated before/after spec tuning (contaminated exploratory run).
3. Regenerate reviewer-package task copies from current revised specs (trajectory_contract now present).
4. Include reproduction commands for case execution only; no oracle score summary.
5. Add reviewer attestation that they did not view raw results.
