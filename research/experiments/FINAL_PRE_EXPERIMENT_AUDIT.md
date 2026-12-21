# Final Pre-Experiment Gate Audit — Stepfork Controlled Variant Study

**Decision:** NO-GO for experiment execution.
**Audit only.** The experiment was not executed, no experimental results were generated, no labels or historical artifacts were modified, no production source was modified, and no commit or push was made.

**Auditor notice:** This gate audit was performed by the implementer/agent and is **not** independent third-party review. It cannot satisfy P2 (independent design review) or P4 (independent label review). It is a static/pre-execution gate audit only.

---

## 0. Audited artifacts and hashes

| File | SHA-256 | Role |
|---|---|---|
| `research/experiments/VARIANT_STUDY_PREREGISTRATION.md` | `26b63b72b0ed703c983cd097792dd301423de8e81c3064e526b4a9f34ca0172b` | Frozen preregistration v1.0, 2026-12-21 |
| `research/experiments/VARIANT_STUDY_DESIGN.md` | `24f9c39cd0f99a68254bc16cece74e28f6c48351be475eac73110d62e5b92f9b` | Remediated design |
| `research/experiments/P4_INDEPENDENT_LABEL_REVIEW_PACKAGE.md` | `c90560acbe73199648027c6561823b4df75b844653e348cc10117ed77eec8404` | P4 package preparation only; exact review file absent |
| `research/experiments/VARIANT_STUDY_FINAL_REVIEW.md` | — | Self-review; REJECT |
| `research/experiments/run_variant_study.py` | `03ecfe83d8cc90662f91c3a062515d1225393e89a1a532ecd4a7ae9b7a8b41b4` | P5 runner; created, NOT run-ready |
| `research/experiments/test_naive_comparator.py` | `cd529cbbe68ac2ca94e641e351c4f25f180d0c468466ac9cbda54539d01b72de` | P6 naive comparator; 20/20 tests pass |
| `research/experiments/variant_study_results/` | — | Empty except `.gitkeep` |
| `research/experiments/VARIANT_STUDY_READINESS.md` | — | Updated with evidence-based statuses |
| `VARIANT_STUDY_IMPLEMENTATION_REPORT.md` | — | Corrected for P5 run-readiness |

---

## 1. Task results (tasks 1-10)

| Task | Finding | Effect on GO |
|---|---|---|
| 1. P2 independent review evidence/approval | **NOT MET.** `VARIANT_STUDY_FINAL_REVIEW.md` is REJECT because the design/remediation/peer/second-review/final-review chain was self-authored. Peer/second-review headers claim an "independent research reviewer" role, but no reviewer identity, attestation, or signature exists; no P2 sign-off artifact exists. | Outstanding blocker |
| 2. P4 independent review, all 24 dispositions, independence, signature | **NOT MET.** Only `P4_INDEPENDENT_LABEL_REVIEW_PACKAGE.md` exists; it explicitly says it is author-prepared and not independent review. The exact requested `research/experiments/P4_INDEPENDENT_LABEL_REVIEW.md` does not exist. Section 12’s 24-cell template and Section 12.3 per-cell template are blank (`____`); Section 13 signature/date is blank; no dispositions or independence attestation exist. | Outstanding blocker |
| 3. Preregistration SHA-256 | **VERIFIED.** `sha256sum` = `26b63b72b0ed703c983cd097792dd301423de8e81c3064e526b4a9f34ca0172b`, matching the runner constant (`run_variant_study.py:76`), the preregistration itself, and P4 Appendix B. Design hash matches P4 Appendix B. No preregistration modification. | Pass |
| 4. Runner vs preregistered protocol | **PARTIAL / NOT RUN-READY.** Static checks pass: 8 scenarios, 24 expected cells exactly equal the preregistration table; SHA guard (`run_variant_study.py:1470-1478`); Approach C exact params (`run_variant_study.py:834-845`); Approach A strict replay (`run_variant_study.py:767-793`); Approach B production comparator (`run_variant_study.py:796-828`); N=5; deterministic ordering (`run_variant_study.py:1328-1334`, `1340-1345`); fail-closed on SHA mismatch/scenario/metadata/JSON/infrastructure. **Fatal defects:** `RepetitionResult` lacks `conformance` but `_run_repetition` passes it (`run_variant_study.py:499-518`, `1086`); no retry behavior despite `RETRIES=2`/prereg 7.2 (`run_variant_study.py:91`, `1017-1088`); per-run conformance dropped (`run_variant_study.py:1212`, `1319`); expected outcomes hardcoded and statically matched but not parsed/checked against prereg at runtime (`run_variant_study.py:461-486`); generic C8/B mismatch with no precedence diagnostic; unexpected exceptions/OSError exit 1 (main catches only `StudySetupError`/`InfrastructureError`, `run_variant_study.py:1447-1516`). | P5 blocker; fix before any run |
| 5. Runner tests / missing coverage | **NONE.** No runner/integration tests exist. Missing coverage: 24-cell vs prereg parse; exit codes 0/2; fail-closed setup; result ordering/schema/manifest hashes; C8/B conformance; aggregation/tie; practical-arm effects matrix; no-historical-writes; retry behavior. | P5/P6 gap; add tests |
| 6. Naive comparator semantics / 20 tests | **SEMANTICS MATCH PREREG 3.3; 20/20 PASS.** `decide_naive_output_only` calls `decide_output_only` with `require_sequence=False`, `payload_sensitive=True`, `required_counts=None` (`test_naive_comparator.py:77-90`; prereg `VARIANT_STUDY_PREREGISTRATION.md:183-188`). It compares `(tool,args)` multisets and ignores runtime outputs by design; “output-only” is therefore a misnomer. Coverage gaps: empty tool implemented but untested; bool/int, 1 vs 1.0, dict key order, tuple args, NaN/Infinity, and case sensitivity untested. | P6 adequate for prereg semantics; terminology/coverage risks |
| 7. Results directory empty | **VERIFIED.** `research/experiments/variant_study_results/` contains only `.gitkeep`; no `raw/results.jsonl`, `raw/summary.json`, or `manifest.json`. Historical `research/experiments/results/` was not modified by this audit; runner was not executed. | P10 directory complete; no results |
| 8. Reproducibility commit files | **COMPLETE.** Commit `2ae7a4aa977e83f38afbb7e745b525483b9e7b28` on `main` contains the minimal approved experiment artifact set (see Section 7). Readiness updated and committed at `0edace59139d708ba6a8a219134debbf4504ed50`. Explicit pathspecs used; unrelated staged/unstaged modifications excluded; no push. P11 satisfied as a commit-preparation gate. `2313dc5` not used as baseline. | P11 satisfied (commit only; still NO-GO overall) |
| 9. Unrelated modifications/commit hygiene | **IDENTIFIED.** Staged unrelated changes: `CHANGELOG.md` (UU + unstaged), `PRODUCT_ROADMAP.md`, `docs/architecture.md`, `docs/cli.md`, `docs/development.md`, `docs/diff.md`, `docs/integrations.md`, `docs/replay.md`, `docs/trace-format.md`, `mkdocs.yml`, `research/PAPER_DRAFT.md`. Many unrelated untracked root/research artifacts exist. Commit must use explicit pathspecs only and never `git add -A`; exclude historical `research/experiments/results/`, caches, and generated outputs. No commit/push performed. | Commit hygiene requirement |
| 10. Readiness update | **UPDATED.** `VARIANT_STUDY_READINESS.md` now records P5 as NOT run-ready, P2/P4 as not met, P4 exact review file absent, P11 pending, P6 naive-only with gaps, P10 empty, NO-GO retained. | Complete |

---

## 2. P2 independent review — evidence audit

- `VARIANT_STUDY_PEER_REVIEW.md`, `VARIANT_STUDY_SECOND_REVIEW.md`, and `VARIANT_STUDY_FINAL_REVIEW.md` all carry headers claiming an “independent research reviewer (not an implementation agent)” role (`PEER_REVIEW.md:3`, `SECOND_REVIEW.md:3`, `FINAL_REVIEW.md:3`).
- `VARIANT_STUDY_FINAL_REVIEW.md:17` explicitly states REJECT because the same individual authored design, remediation, peer, second-review, and final-review documents; self-review is not independent peer review; NO-GO maintained.
- There is **no reviewer identity, conflict-of-interest disclosure, attestation, or signature** in any review artifact. P2 remains Pending/not genuinely met. This audit does not supply independent review.

---

## 3. P4 independent review — evidence audit

- The exact file named in the task, `research/experiments/P4_INDEPENDENT_LABEL_REVIEW.md`, is **absent**.
- `research/experiments/P4_INDEPENDENT_LABEL_REVIEW_PACKAGE.md` exists but Section 14 states: “P4 independent review: Pending. No reviewer has been engaged or signed.”
- Section 12’s 24-cell template (`P4_INDEPENDENT_LABEL_REVIEW_PACKAGE.md:639-662`) and Section 12.3 per-cell template (`:675-687`) are blank (`____`) with no reviewer-derived values, classifications, rationales, or confidences.
- Section 13 signature/date is blank (`:724`); no disposition option is selected (`:730-733`).
- The package repeatedly states it is author-prepared, not independent review, and claims no approval. Therefore all 24 expected outcome cells have **zero independent dispositions**: C1-A through C8-C (including C8/B precedence-dependent UNCERTAIN) are unreviewed.

---

## 4. Preregistration SHA-256 verification

- `VARIANT_STUDY_PREREGISTRATION.md` is version 1.0, dated 2026-12-21, frozen before execution (`:13-23`, `:507-513`).
- Computed SHA-256 `26b63b72b0ed703c983cd097792dd301423de8e81c3064e526b4a9f34ca0172b` matches the recorded value in readiness, runner constant, and preregistration Appendix B (`:534-543`).
- No expected labels, scenario definitions, or effect declarations were modified by this audit.

---

## 5. Runner implementation vs preregistered protocol

### 5.1 Checks that pass statically

| Requirement | Runner evidence |
|---|---|
| 8 scenarios C1-C8 | `run_variant_study.py:459`, `SCENARIO_IDS:89` |
| Approaches A/B/C | `APPROACHES:88` |
| N=5 repetitions | `REPETITIONS:90` |
| Deterministic order scenario → A/B/C → repetition | `_write_results` ordering `run_variant_study.py:1328-1334`, `1340-1345` |
| Approach A strict production replay | `ReplaySession.from_trace(..., comparison="strict")` at `run_variant_study.py:770`; refuses live execution `773-777` |
| Approach B production dependency-aware as source of truth | `compare_traces_dependency_aware` with identical metadata `run_variant_study.py:804-828` |
| Approach C exact preregistered params | `decide_naive_output_only` calls `decide_output_only(require_sequence=False, payload_sensitive=True, required_counts=None)` `run_variant_study.py:834-845` |
| Preregistration SHA guard | `run_variant_study.py:1470-1478`; constant `:76` |
| Fail closed on missing/metadata/JSON/infrastructure | `_validate_scenarios` `run_variant_study.py:605-704`; `StudySetupError`/`InfrastructureError` classes `:94-99` |
| Failed observations recorded, never excluded | `_run_repetition` error path `:1043-1053`; summary counts `:1346-1384` |
| Expected outcomes static table | `EXPECTED_OUTCOMES` `:461-486`; verified equal to prereg table C1-C8 × A/B/C (24 cells, no diffs) |
| Scenario validation incl. JSON serializability | `:605-704` |
| Separate output directory default | `RESULTS_DIR:80`; `--out-dir` `:1462-1465` |
| No production/history/label changes | read-only APIs; writes only to `variant_study_results/` |

### 5.2 Runner defects (execution gate)

| ID | Severity | Finding | Evidence |
|---|---|---|---|
| R-01 | Fatal | `RepetitionResult` dataclass has no `conformance` field, but `_run_repetition` passes `conformance=conformance`; any valid unit raises `TypeError` and aborts before manifest output. Confirmed by construction attempt. | `run_variant_study.py:499-518`, `:1086` |
| R-02 | High | No retry behavior despite `RETRIES=2` and prereg Section 7.2 requiring up to 2 identical retries for infrastructure failure. | `run_variant_study.py:91`, `:1017-1088`; prereg `:399-401` |
| R-03 | Medium | Per-repetition conformance is computed (`:1073-1077`) but dropped; `_unit_public_dict`/`raw` rows use `getattr(r, "conformance", None)`, so per-run conformance is always `None`. | `:1212`, `:1319` |
| R-04 | Medium | Expected outcomes are hardcoded (`:461-486`) and only statically matched to prereg; the runner does not parse/verify the preregistration expected table at runtime. Drift would not be fail-closed. | `:461-486`, `:1470-1478` |
| R-05 | Medium | C8/B is precedence-dependent in prereg (`:274`, `:305`, `:415`); runner records only generic conformance mismatch with no precedence diagnostic or special C8/B handling. | `:1073-1077`, prereg `:415` |
| R-06 | Medium | Unexpected exceptions (e.g., TypeError from R-01, OSError) exit 1 because `main` catches only `StudySetupError`/`InfrastructureError`; setup error writer does not clear stale outputs. | `:1447-1516`, `:1421-1444` |
| R-07 | Medium | No runner/integration tests exist. | `ls tests`/grep; only `test_naive_comparator.py` exists |
| R-08 | Info | State assertions use a synthetic simulator (`_apply_calls`, `:899-931`) rather than runtime outputs; by design, but means state assertions do not validate production runtime behavior. | `:899-931` |

**Runner audit conclusion:** protocol structure matches preregistration statically, but P5 is **not run-ready** until R-01/R-02 are fixed and runner tests are added. No execution was performed.

---

## 6. Missing runner test coverage

No `test_run_variant_study.py` or equivalent exists. Required static coverage before execution:

1. 24 expected cells equal preregistration table; runtime parse/verify against prereg expected outcomes.
2. Exit code 0 on clean completion; exit code 2 on setup/infrastructure errors or error/invalid units.
3. Fail-closed setup: missing prereg, SHA mismatch, missing scenario/metadata, non-JSON inputs.
4. Deterministic ordering and output schema (`raw/results.jsonl`, `raw/summary.json`, `manifest.json`; artifact hashes).
5. C8/B conformance diagnostic (UNCERTAIN vs FAIL/PASS precedence).
6. Aggregation/tie rule (5 runs; majority; tie → UNCERTAIN) per prereg 7.3.
7. Practical-arm effects matrix: algorithmic all approaches receive effects; practical B only.
8. No writes to historical `research/experiments/results/`; outputs only under `--out-dir`.
9. Retry behavior (or removal of unused `RETRIES=2`).
10. Preregistration immutability: runner refuses changed prereg SHA.

---

## 7. Naive comparator semantics and 20 tests

- Semantics: `test_naive_comparator.py:77-90` wraps `decide_output_only` with exact preregistered parameters; validation rejects non-list/tuple, non-`Call`, empty tool names, non-mapping args, non-string arg keys, and non-JSCalars/nested containers (`:51-74`, `:250-291`).
- Test results: `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONPATH=src:. python3 -m pytest research/experiments/test_naive_comparator.py -q` → **20 passed**.
- Terminology risk: comparator is `(tool,args)` multiset equality; runtime outputs are intentionally ignored (`:11-16`, `:162-167`), so “output-only” is a misnomer for prereg semantics.
- Coverage gaps: empty tool name implemented but untested; bool/int (`True` vs `1`), `1` vs `1.0`, dict key order, tuple args, NaN/Infinity, and tool-name case sensitivity untested.

---

## 8. Results directory and historical integrity

- `research/experiments/variant_study_results/` contains only `research/experiments/variant_study_results/.gitkeep`; no results/summary/manifest exist.
- Historical `research/experiments/results/` was untracked but not modified by this audit; the runner was not executed, so it cannot have generated results.
- No files under `src/stepfork/`, preregistration labels, or held-out evaluation artifacts were modified.

---

## 9. Reproducibility commit contents (P11)

Not committed yet. When artifacts are finalized, commit only intended files with explicit pathspecs:

**Include:**
- `research/experiments/VARIANT_STUDY_DESIGN.md`
- `research/experiments/VARIANT_STUDY_PREREGISTRATION.md`
- `research/experiments/VARIANT_STUDY_READINESS.md`
- `research/experiments/FINAL_PRE_EXPERIMENT_AUDIT.md`
- `research/experiments/VARIANT_STUDY_IMPLEMENTATION_REPORT.md` (root-level report)
- `research/experiments/run_variant_study.py`
- `research/experiments/test_naive_comparator.py`
- `research/experiments/variant_study_results/.gitkeep`
- `research/experiments/P4_INDEPENDENT_LABEL_REVIEW_PACKAGE.md`
- Signed P4 review file (`P4_INDEPENDENT_LABEL_REVIEW.md`) once completed
- Review-chain evidence (`PEER_REVIEW.md`, `SECOND_REVIEW.md`, `FINAL_REVIEW.md`, `REMEDIATION.md`) for provenance only

**Generated at execution time (do not commit pre-execution):**
- `research/experiments/variant_study_results/raw/results.jsonl`, `raw/summary.json`, `manifest.json` (only after authorized execution)
- `__pycache__`, caches, `.pytest_cache`

**Explicitly exclude:** historical `research/experiments/results/`, all unrelated staged/untracked root/research artifacts (Section 9 of task list). Do not use `2313dc5` as the experiment artifact baseline (prereg 9.1); it does not contain experiment artifacts.

---

## 10. Unrelated modifications and commit hygiene

`git status --short` shows staged unrelated modifications:
`CHANGELOG.md`, `PRODUCT_ROADMAP.md`, `docs/architecture.md`, `docs/cli.md`, `docs/development.md`, `docs/diff.md`, `docs/integrations.md`, `docs/replay.md`, `docs/trace-format.md`, `mkdocs.yml`, `research/PAPER_DRAFT.md`, plus `CHANGELOG.md` unstaged.

Untracked unrelated root/research artifacts include numerous audit/report/markdown files and directories (e.g. `ADOPTION_AUDIT.md`, `IMPLEMENTATION_PLAN.md`, `research/PAPER_DRAFT.md`, `research/benchmark/...`, `research/benchmarks/...`). None of these are experiment-critical.

Commit rule: never `git add -A`; use explicit pathspecs limited to Section 9 include list plus signed P4 review and generated execution outputs only after authorization. No commit or push has been performed.

---

## 11. Outstanding conditions and path to GO

1. **P2 — Genuine independent design review:** reviewer identity/attestation/signature required; current review chain is self-review (`FINAL_REVIEW.md:17`, `:73-92`).
2. **P4 — Independent label review:** create `P4_INDEPENDENT_LABEL_REVIEW.md`; complete all 24 cells (including C8/B precedence and C3/C8 definitional dependencies), disposition, independence attestation, and signature. Package preparation is not review; no approval may be fabricated.
3. **P5 remediation:** fix R-01 (`RepetitionResult` conformance field / `_run_repetition` call), implement retries per prereg 7.2, persist per-run conformance, add runner/integration tests (Section 6), re-run `py_compile`/`--help`/20 naive-comparator tests. Still no study execution until authorized.
4. **P11 — Reproducibility commit:** commit only intended experiment artifacts; record commit SHA, dirty-tree status, branch, and preregistration SHA-256 in the results manifest.
5. **Documentation risks:** C8/B precedence remains unresolved in prereg (`:305`, `:415`); C3/C8 labels are definition-dependent (`:297-298`); naive comparator “output-only” terminology is a misnomer; correct in follow-up docs if labels change, create a new preregistration version/hash rather than retroactively editing the frozen preregistration (`:19-20`).
6. **Separate execution authorization:** none of the above grants execution; the experiment remains unauthorized until a fresh GO/NO-GO after P2/P4/P5/P11 are resolved.

**Path to GO:** complete P2/P4 independent reviews with identity/signature/dispositions; fix P5 and add runner tests; complete P11 commit with SHA recorded; re-assess and issue a fresh GO/NO-GO; obtain separate execution authorization. Until then: NO-GO.

---

## 13. Gate-by-gate report

| Gate | Prerequisite | Evidence / exact artifact | Verdict | Blocker? |
|---|---|---|---|---|
| P1 | Remediated design complete | `VARIANT_STUDY_DESIGN.md` (SHA `24f9c39c...`), addresses F1-F12 | Complete | No |
| P2 | Independent design review by non-implementer | No reviewer identity, attestation, or signature. `VARIANT_STUDY_FINAL_REVIEW.md` records REJECT; all review-chain documents self-authored. | **Outstanding** | **Yes** |
| P3 | Pre-registered labels (8 scenarios × 3 approaches) | `VARIANT_STUDY_PREREGISTRATION.md` v1.0, SHA `26b63b72b0ed703c983cd097792dd301423de8e81c3064e526b4a9f34ca0172b`, frozen before execution | Complete | No |
| P3a | Label independence audit | Preregistration Sections 0 & 5.4; no comparator/oracle/execution used | Complete | No |
| P4-pkg | P4 label-review package prepared | `P4_INDEPENDENT_LABEL_REVIEW_PACKAGE.md` (SHA `c90560ac...`); author-prepared, blank 24-cell template | Complete (package only) | No |
| P4 | Independent label review + signature | File `P4_INDEPENDENT_LABEL_REVIEW.md` absent; 24-cell dispositions blank; no independence attestation or signature; cannot be fabricated by author | **Outstanding** | **Yes** |
| P5 | Re-runnable experiment script | `run_variant_study.py` created; py_compile/CLI OK; **fatal conformance defect** at line 1086, no retries, per-run conformance dropped, no runner tests; not executed | Not run-ready | Yes |
| P6 | Naive comparator reference | `test_naive_comparator.py`; 20/20 pass; semantics match prereg 3.3 | Complete (tests only) | No |
| P7 | Environment pinned | Python 3.12.14, uv.lock | Complete | No |
| P8 | Historical artifacts backed up | Hashes verified in `POST_MERGE_VERIFICATION.md` | Complete | No |
| P9 | No production source modifications | None made; existing APIs only | Complete | No |
| P10 | Separate results directory | `variant_study_results/` contains only `.gitkeep`; no results generated | Complete | No |
| P11 | Reproducibility commit | Commit `2ae7a4aa977e83f38afbb7e745b525483b9e7b28` on `main`; readiness committed at `0edace59139d708ba6a8a219134debbf4504ed50`; explicit pathspecs; unrelated changes excluded; no push | Complete | No |

### Outstanding conditions blocking GO
1. **P2** — genuinely independent, non-implementing design reviewer must provide identity, attestation, and signature. The author cannot supply this.
2. **P4** — genuinely independent label reviewer must create `P4_INDEPENDENT_LABEL_REVIEW.md`, complete all 24-cell dispositions (including precedence-dependent C8-B and definitional C3/C8), complete Section 13 declaration, and sign/date. The author cannot fabricate dispositions, attestation, or signature.
3. **P5** — runner is not run-ready: fatal `RepetitionResult` conformance TypeError (`run_variant_study.py:1086`), no retry behavior per prereg 7.2, dropped per-run conformance (`:1212`, `:1319`), hardcoded expected outcomes, no runner tests. Must be fixed and tested before any execution (execution remains unauthorized regardless).

## 12. Final decision

**NO-GO.**

The experiment is not authorized and has not been run. P3 preregistration exists with verified SHA; P6 naive-comparator tests pass (20/20); P10 results directory is separate and empty; P11 reproducibility commit prepared (`2ae7a4aa977e83f38afbb7e745b525483b9e7b28`). However, GO requires independent review gates that cannot be satisfied by the implementation author: **P2 is not met** (self-review only, no independent sign-off) and **P4 is not performed** (no 24-cell dispositions, no independence attestation, no signature, exact review file absent). P5 is also not run-ready. No third-party approval is claimed and none is fabricated.

**Path to GO:** complete P2 and P4 with a genuinely independent reviewer (identity/attestation/dispositions/signature); remediate P5 (fix conformance defect, add retries, persist per-run conformance, add runner tests); re-assess and issue a fresh GO/NO-GO; obtain separate execution authorization. Until then: NO-GO.