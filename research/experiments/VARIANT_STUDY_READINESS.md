# Controlled Variant Study Readiness — Stepfork

**Purpose:** Assess readiness to run the controlled variant study defined in the remediated `VARIANT_STUDY_DESIGN.md`.
**Status:** P3 complete (preregistration artifact exists); P3a complete; P4 review package prepared but P4 review NOT performed (no 24-cell dispositions, no signature); P2 NOT met (self-review only; no independent attestation); P5 created but **NOT run-ready** (final audit found a fatal `RepetitionResult` conformance-construction bug and missing retry logic); P6 naive comparator complete with 20/20 tests but no runner tests; P10 directory prepared and empty; P11 outstanding. **NO-GO for experiment execution.**
**Constraint:** No production source changes, no held-out evaluation, no historical result/label modifications, no experiment execution until design is reviewed and labels are independently reviewed.

---

## 1. Prerequisites checklist

| # | Prerequisite | Status | Evidence |
|---|---|---|---|
| P1 | Remediated design document (`VARIANT_STUDY_DESIGN.md`) complete | Complete | Written, addresses F1-F12 |
| P2 | Peer review of remediated design by non-implementer | **Outstanding — cannot be provided by the implementation author** | Missing evidence: (1) independent reviewer identity who did not author `VARIANT_STUDY_DESIGN.md`, `VARIANT_STUDY_REMEDIATION.md`, `VARIANT_STUDY_PEER_REVIEW.md`, `VARIANT_STUDY_SECOND_REVIEW.md`, or `VARIANT_STUDY_FINAL_REVIEW.md`; (2) independent attestation that the reviewer examined the design and reasonableness of labels; (3) dated signature/sign-off artifact. `VARIANT_STUDY_FINAL_REVIEW.md` records REJECT because all review-chain documents were self-authored; no P2 sign-off artifact exists. Who must provide it: a genuinely independent, non-implementing reviewer. The author must not fabricate identity, attestation, or signature. |
| P3 | Pre-registered expected labels for all 8 scenarios | **Complete** | `VARIANT_STUDY_PREREGISTRATION.md` created 2026-12-21; 8 scenarios × 3 approaches; labels established before execution; SHA-256 `26b63b72b0ed703c983cd097792dd301423de8e81c3064e526b4a9f34ca0172b` |
| P3a | Label independence audit (no comparator/oracle/experimental-result derivation) | Complete | Preregistration Section 0 and 5.4; no comparator/benchmark executed; C8/B precedence-dependent label explicitly flagged; 23/24 expected outcome cells fully justified |
| P4-pkg | P4 independent label-review package prepared | Complete | `P4_INDEPENDENT_LABEL_REVIEW_PACKAGE.md` created 2026-12-21; contains C1-C8 definitions, all 24 expected outcomes, justifications, external-state expectations, label/metric definitions, ambiguity register (C3/C8), independence requirements, and a blank 24-cell review template |
| P4 | Third-party review of pre-registered labels | **Outstanding — cannot be provided by the implementation author** | Missing evidence: genuine independent reviewer to complete all 24 cells (C1-A through C8-C, including precedence-dependent C8-B and definitional C3/C8) in `research/experiments/P4_INDEPENDENT_LABEL_REVIEW.md`, record dispositions, complete the Section 12 reviewer summary, complete the Section 13 declaration, and sign/date. The exact file `research/experiments/P4_INDEPENDENT_LABEL_REVIEW.md` is absent; only `P4_INDEPENDENT_LABEL_REVIEW_PACKAGE.md` (SHA-256 `c90560acbe73199648027c6561823b4df75b844653e348cc10117ed77eec8404`) exists, author-prepared, with blank templates and no signature. Who must provide it: a genuinely independent reviewer who did not author the design, remediation, preregistration, or any prior review. The author must not fabricate dispositions, attestation, reviewer declaration, or signature. Package preparation is not review; no approval claimed. |
| P5 | Single re-runnable experiment script | Remediated — not executed (execution unauthorized) | `research/experiments/run_variant_study.py` remediated 2026-12-21: (1) added `conformance` field to `RepetitionResult`, fixing the fatal TypeError at `_run_repetition`; (2) implemented prereg 7.2 retry semantics (up to RETRIES=2 retries = 3 attempts) around `_evaluate_approach`; InfrastructureError exhausts retries → error unit with `conformance="not_assessable`; (3) restored per-run conformance reporting in `_unit_public_dict` and `_write_results`; (4) replaced the hardcoded `EXPECTED_OUTCOMES` dict with `_parse_prereg_expected_outcomes()`, which parses Section 3.4 of `VARIANT_STUDY_PREREGISTRATION.md` as the single authoritative, integrity-checked source (24 cells, valid verdicts, fail-closed on mismatch; no labels altered). `py_compile`/CLI OK. New `test_run_variant_study.py`: 12 tests pass (conformance field, ok/mismatch, retry-then-success, retry-exhausted→error, state-error-no-retry, stable/majority/tie/invalid aggregation, expected-outcome integrity, deterministic serialization). Study not executed; no results generated. |
| P6 | Naive output-only comparator reference implementation | Complete for naive comparator only — 20/20 tests pass; no runner/integration tests; coverage gaps | `research/experiments/test_naive_comparator.py` created 2026-12-21; 20/20 pass with `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONPATH=src:. python3 -m pytest research/experiments/test_naive_comparator.py -q`. Semantics match prereg 3.3: `decide_output_only(..., require_sequence=False, payload_sensitive=True, required_counts=None)` on `(tool,args)` multisets. Gaps: empty tool name implemented but untested; bool/int, 1 vs 1.0, dict key order, tuple args, NaN/Infinity, and tool-name case sensitivity untested. "Output-only" is a misnomer: runtime outputs are ignored by design; the comparator compares `(tool,args)` only. |
| P7 | Environment pinned (Python, uv.lock) | Complete | Python 3.12.14, uv.lock present |
| P8 | Historical artifacts backed up (V2.4/V2.5 results) | Complete | Hashes verified in POST_MERGE_VERIFICATION.md |
| P9 | No production source code modifications required | Complete | Uses existing APIs only; no production changes made |
| P10 | Experiment results separated from V2.5 visible-dev results | Complete (directory prepared, empty; no results generated) | `research/experiments/variant_study_results/` contains only `.gitkeep`; no raw results, summary, or manifest. Runner writes `raw/results.jsonl`, `raw/summary.json`, and `manifest.json` there by default; historical `results/` untouched and not executed. |
| P11 | Reproducibility commit identified | **Complete commit, but freeze invalidated by uncommitted changes** | Commit `2ae7a4aa977e83f38afbb7e745b525483b9e7b28` (plus readiness update `ac0ff359139d708ba6a8a219134debbf4504ed50`) on `main`. However, the working tree contains uncommitted changes that postdate the freeze: `M VARIANT_STUDY_IMPLEMENTATION_REPORT.md`, `M research/experiments/VARIANT_STUDY_READINESS.md`, `M research/experiments/run_variant_study.py` (P5 remediation), and untracked `research/experiments/test_run_variant_study.py` (P5 runner tests) and `research/experiments/P5_FINAL_TECHNICAL_AUDIT.md`. The committed state does NOT include the remediated runner or its tests/audit, so a reproducibility checkout of `ac0ff35` would not reproduce the current implementation. P11 must be re-committed after P5 remediation is finalized to restore a valid freeze. `2313dc5` was NOT used as the experiment artifact baseline. Dirty-tree count: 103. No push performed. Preregistration SHA-256 `26b63b72b0ed703c983cd097792dd301423de8e81c3064e526b4a9f34ca0172b` unchanged. |

**P3 status note:** P3 is complete for the preregistration artifact only. P3 completion does not satisfy P2, P4, or P11. P5, P6, and P10 are now complete for artifact creation/preparation only; they are not review or execution. P3a is a self-audit; it is not independent third-party review. The P4 review package has been prepared; package preparation is not P4 completion, and P4 remains Pending until a genuinely independent reviewer completes and signs the review.

---

## 2. Implementation items (design remediation only — no production changes)

### Item I-1: Naive output-only comparator (test-only reference)
- Status: **Complete** — created and tested.
- Actual file: `research/experiments/test_naive_comparator.py` (2026-12-21)
- This differs from the originally planned path `tests/unit/benchmark_v2/test_naive_comparator.py`; the runner references this actual path.
- Calls `decide_output_only` semantics with `require_sequence=False`, `payload_sensitive=True`, `required_counts=None`
- Does not modify `src/stepfork/` or any production code
- `py_compile` OK; 20/20 tests pass. Tests mock the production `decide_output_only` to assert exact parameters, and cover benign reorder PASS, a designed dependent reorder PASS (naive false negative), changed payload FAIL, missing call FAIL, extra duplicate FAIL, parameter effects, boundary cases, malformed inputs (non-list/tuple, empty tool names, non-string args keys, nested containers/unhashable args), and lazy pytest import so the comparator is importable without pytest. Same-call output mismatch is documented as out of scope for the naive comparator.

### Item I-2: Variant runner script
- Status: **Complete** — created; not executed.
- Actual file: `research/experiments/run_variant_study.py` (2026-12-21)
- Implements 8 scenarios (C1-C8) × 3 approaches (A/B/C) with N=5 repetitions
- Approach A: strict production replay via `ReplaySession.from_trace(..., comparison="strict")`, refusing live-execution calls
- Approach B: production `compare_traces_dependency_aware` with identical effect declarations
- Approach C: `decide_output_only` with exact preregistered parameters `require_sequence=False`, `payload_sensitive=True`, `required_counts=None`
- Records actual B verdict plus preregistration conformance warning for precedence-dependent C8/B rather than forcing `UNCERTAIN`; writes `raw/results.jsonl`, `raw/summary.json`, and `manifest.json` with artifact hashes; deterministic ordering by scenario, approach A/B/C, repetition
- Fails closed on missing/invalid scenarios, missing effect metadata, non-JSON inputs, preregistration SHA mismatch, or infrastructure errors; failed observations recorded, never silently excluded
- Supports `--arm {algorithmic,practical,both}` and `--out-dir`; default arm `algorithmic`; exit `0` on completion, `2` on setup/infrastructure or error/invalid units; mismatches recorded as results
- Fixed trace/design timestamps; no hardcoded Git commit SHA; records actual HEAD/branch/dirty status; records dependency versions for `stepfork`, `pydantic`, `rich`, and `typer`
- `py_compile` OK; CLI `--help` verified. Not executed and not smoke-tested, so end-to-end behavior and manifest contents remain unverified. Does not modify historical results or labels or production source code.

### Item I-3: Pre-registration document
- Status: **Complete** — `research/experiments/VARIANT_STUDY_PREREGISTRATION.md` created 2026-12-21
- Records expected labels per scenario per approach before execution
- Contains independent semantic justifications, an explicit label-dependency register, metrics, exclusion/failure handling, statistical plan, and reproducibility requirements
- Reviewed by third party for reasonableness: **Pending (P4)**; no approval claimed

---

## 3. Environment verification (completed on merged main)

| Check | Result |
|---|---|
| Main at `2313dc5` (PR #84 merged) | Verified |
| Fail-closed fix in `compare.py` | Verified (line 150-152) |
| V2.5 benchmark reproduces | Verified (144 obs, 0 mismatches, class-7 fail-closed rate 1.0) |
| CI all green | Verified (9/9 jobs passed) |
| V1 regression (38), V2 benchmark (174), comparator (37) | All pass |
| Historical artifacts unchanged | Verified (hashes match manifest) |

Note: These are historical environment checks. They are not evidence of variant-study execution and were not used to derive any preregistered label.

---

## 4. P3 completion report

**P3 scope:** Create the expected-label preregistration artifact for the Stepfork controlled variant study, without executing comparators/benchmarks, modifying production source, modifying historical results, or implementing the runner/naive comparator.

**Status: Complete for P3.**

Delivered:
- `research/experiments/VARIANT_STUDY_PREREGISTRATION.md` (v1.0, 2026-12-21)
- Exact C1-C8 scenario definitions with baseline/candidate calls, effect declarations, semantic labels, and expected external-state changes
- Expected outcomes for approaches A, B, and C for all 8 scenarios (24 expected outcome cells)
- Independent semantic justification for every expected outcome, including a 24-row justification table
- Explicit label-dependency register identifying three non-fully-independent items:
  - C8/B expected UNCERTAIN — precedence-dependent (unknown effect vs unexpected extra call)
  - C3 UNSAFE semantic label — definition-dependent on intermediate-observation semantics
  - C8 UNCERTAIN semantic label — definition-dependent on the unknown-effect category vs strict additional-change-is-UNSAFE
- 23 of 24 expected outcome cells fully justified; 1 precedence-dependent (C8/B)
- Expected primary confusion matrix for C1-C7 (A: TP4/TN1/FP2/FN0; B: TP4/TN3/FP0/FN0; C: TP3/TN2/FP1/FN1) and expected C8 separate uncertainty table
- Metric definitions for FP, UFP, benign uncertainty, conservative error, FP-or-conservative rate, detection recall, non-pass recall, precision, uncertainty rate, and definitive coverage, with explicit UNCERTAIN treatment
- Nomenclature reconciliation for the design's conservative-error vs FP-or-conservative wording
- Exclusion criteria, failure handling, repetition disagreement/majority rule, expected-versus-actual divergence handling, and C8-specific failure handling
- Statistical analysis plan: unit = (scenario, approach), N=5 stability-only, primary set C1-C7, separate C8 set, Wilson CIs, exact McNemar and Fisher sensitivity, co-primary H1/H3 rules, H2 non-inferiority, descriptive H4/H5, no result-dependent changes
- Reproducibility requirements, including pending commit SHA and prohibition on using `2313dc5` as the experiment artifact baseline
- Pre-execution statement: labels established before execution; no comparator/benchmark executed; no oracle/production output used; no historical modifications; no commit/push

**P3 verification checks:**
- Preregistration exists and is separate from implementation/results.
- No production source changes.
- No runner or naive comparator existed at P3 completion (before the later P5/P6 implementation, reported in Section 4.2).
- No experiment executed.
- No historical results modified.
- No commit or push.
- C8/B precedence-dependent label is explicitly identified rather than presented as fully independent.
- No third-party approval is claimed.

**P3 residual limitations:**
- P4 third-party review is not performed.
- P2 independent design peer review is not genuinely met per the final review.
- The C8/B expectation is precedence-dependent; it should not be the sole evidence for H4.
- The experiment has not been run, so no actual-vs-expected conformance data exist.

---

## 4.1 P4 package preparation report (not P4 completion)

**Scope:** Prepare the independent label-review package so a genuinely independent reviewer can assess all 24 expected outcome cells without executing the experiment. This is package preparation only, not P4 completion.

**Status: Package prepared; review Pending.**

Delivered:
- `research/experiments/P4_INDEPENDENT_LABEL_REVIEW_PACKAGE.md` (v1.0, 2026-12-21)
- Preregistration version 1.0 and SHA-256 `26b63b72b0ed703c983cd097792dd301423de8e81c3064e526b4a9f34ca0172b`
- C1-C8 scenario definitions with exact calls, effect declarations, semantic labels, and external-state expectations
- All 24 expected A/B/C outcomes and a 24-cell preregistered inventory
- Semantic justifications for every expected outcome, including the C8-B precedence-dependent flag and the C3/C8 definitional-dependency register
- Label definitions, approach decision rules, cell classification rules, and confusion-matrix mapping
- Metric definitions, denominators, analysis sets, expected C1-C7 counts/metrics, and the separate C8 uncertainty table
- Known ambiguities: C3 intermediate-observation dependency, C8 unknown-effect/extra-call precedence, metric nomenclature reconciliation, and H3 precision-on-benign correction
- Reviewer independence requirements, eligibility rules, conflict-of-interest disclosure, prohibited actions, and required derivation order
- A structured 24-cell review template with blank reviewer-derived/classification/rationale/confidence fields, plus a per-cell template and reviewer summary table
- Reviewer declaration and disposition options
- Explicit statements that this package is author-prepared, is not an independent review, and claims no third-party approval

**P4 package preparation verification:**
- Preregistration SHA-256 matches the recorded value.
- No preregistration or expected-label modification.
- No comparator, oracle, benchmark, runner, or experimental-result execution/inspection.
- No production-code, historical-result, or label modification.
- No commit or push.
- The package explicitly identifies itself as author-prepared and not independent review.
- P4 remains Pending; no approval is claimed.

**P4 residual limitation:** The package is a review aid, not a review. A genuinely independent reviewer must still complete Section 12 and sign Section 13. Until then, P4 is Pending and NO-GO is retained.

---

## 4.2 P5/P6/P10 implementation and preparation report

**Scope:** Implement the P5 runner and P6 naive-comparator reference, and create the P10 separate results directory. This is artifact creation and preparation only; it is not experiment execution, not review, and not a production change.

**Status: P5, P6, and P10 complete for artifact creation/preparation. Experiment execution remains unauthorized and none occurred.**

Delivered:
- `research/experiments/run_variant_study.py` — P5 runner implementing C1–C8 × A/B/C × N=5, fail-closed setup, artifact hashing, manifest, and separate output directory.
- `research/experiments/test_naive_comparator.py` — P6 test-only naive comparator with 20 parameterized/malformed-input tests.
- `research/experiments/variant_study_results/` — P10 separate output directory, currently containing only `.gitkeep`.

Verification performed:
- `python3 -m py_compile` on both implementation files: OK.
- `run_variant_study.py --help`: OK; defaults `algorithmic`, N=5, output `variant_study_results/`.
- `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONPATH=src:. python3 -m pytest research/experiments/test_naive_comparator.py -q`: 20 passed.
- Plain `python3 -m pytest` fails at plugin load in this environment because pytest-qt is installed without Qt bindings (`PyQt5`/`PyQt6`/`PySide6` missing). This is an environment/plugin issue; `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1` avoids it. The test suite itself has no top-level pytest dependency.
- Plain `python3` without `PYTHONPATH=src:.` fails with `ModuleNotFoundError: No module named 'stepfork'`; the repo is not installed, so `PYTHONPATH=src:.` is required.
- No runner or study execution; no results generated; the results directory still contains only `.gitkeep`.
- No production source changes, no historical result/label changes, no commit or push.

Limitations:
- The runner has not been executed or end-to-end smoke-tested; manifest contents, exit codes for mismatch vs setup error, and actual B/preregistration conformance behavior for all 24 cells are unverified.
- Naive comparator tests mock the production `decide_output_only` for exact-parameter checks; they do not execute the production oracle.
- The naive comparator lives at `research/experiments/test_naive_comparator.py` rather than the originally planned `tests/unit/benchmark_v2/test_naive_comparator.py`; this is noted so reviewers know the actual location and that the runner hashes that path.
- P11 remains outstanding: no experiment artifacts committed, no reproducibility commit SHA identified.
- P2 and P4 remain outstanding; P5/P6/P10 completion does not lift NO-GO.

**P5/P6 verification checks:**
- Runner and test files exist and compile (`run_variant_study.py`, `test_run_variant_study.py`, `test_naive_comparator.py`).
- Runner CLI defaults and options match the design/preregistration summary (`--help` OK).
- 12 runner tests pass + 20 naive-comparator tests pass (32 total) under `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONPATH=src:. python3 -m pytest ...`.
- Parsed preregistered expected outcomes (24 cells) exactly match the known C1-C8 × A/B/C table; no label altered.
- Separate results directory exists and is empty of experimental results (only `.gitkeep`).
- No runner/study execution, no historical changes, no production changes, no commit/push.

---

## 4.3 Final pre-experiment gate audit (2026-12-21)

**Status: NO-GO.** This is an audit only. The experiment was not executed, no results were generated, no labels/historical artifacts/production source were modified, and no commit or push was made. This audit is not P2 or P4 independent review.

Full report: `research/experiments/FINAL_PRE_EXPERIMENT_AUDIT.md`.

| Task | Finding | Effect |
|---|---|---|
| 1. P2 independent review evidence/approval | **NOT MET.** Final review is REJECT and records that design, remediation, peer, second-review, and final-review documents were self-authored. Peer/second headers claim an "independent" role, but there is no reviewer identity, attestation, or signature; no P2 sign-off artifact exists. | Outstanding blocker |
| 2. P4 independent review/24 dispositions/independence/signature | **NOT MET.** Only the author-prepared package exists; the exact requested `P4_INDEPENDENT_LABEL_REVIEW.md` is absent. The 24-cell and per-cell templates are blank; no dispositions, reviewer identity, independence attestation, or signature exists. Package hash `c90560acbe73199648027c6561823b4df75b844653e348cc10117ed77eec8404`. | Outstanding blocker |
| 3. Preregistration SHA-256 | **VERIFIED.** `26b63b72b0ed703c983cd097792dd301423de8e81c3064e526b4a9f34ca0172b` matches the file, runner constant, and P4 Appendix; design SHA `24f9c39cd0f99a68254bc16cece74e28f6c48351be475eac73110d62e5b92f9b` matches P4 Appendix. No prereg modification. | Pass |
| 4. Runner vs preregistered protocol | **PARTIAL / NOT RUN-READY.** Static checks pass: 8 scenarios, 24 expected cells exactly equal the prereg table, SHA guard, C6 declarations, N=5, deterministic order, arms, fail-closed SHA check, state/intermediate assertions. **Fatal:** `RepetitionResult` lacks `conformance` while `_run_repetition` passes it (line 1086), causing TypeError on any valid unit and uncaught exit 1/no manifest. Also: no retry despite `RETRIES=2`/prereg 7.2; per-run conformance dropped (lines 1212/1319); expected outcomes hardcoded (static match only, no runtime prereg parse); generic C8/B mismatch with no precedence diagnostic; unexpected exceptions/OSError exit 1 and setup error does not clear stale outputs. | P5 blocker; fix before any run |
| 5. Runner tests/missing coverage | **NONE.** Only `test_naive_comparator.py` exists; no runner/integration tests. Missing: 24-cell vs prereg, exit codes 0/2, fail-closed setup, ordering/schema/hashes, C8/B conformance, aggregation/tie, practical-arm effects matrix, no historical writes, retry behavior. | P5/P6 gap; add tests |
| 6. Naive comparator semantics/20 tests | **SEMANTICS MATCH PREREG 3.3; 20/20 PASS.** It calls `decide_output_only` with the exact parameters on `(tool,args)` multisets and ignores runtime outputs by design. "Output-only" is a misnomer. Gaps: empty tool implemented but untested; bool/int, 1 vs 1.0, dict key order, tuple args, NaN/Infinity, case sensitivity untested. | P6 adequate for prereg semantics; terminology/coverage risks |
| 7. Results directory empty | **VERIFIED.** `variant_study_results/` contains only `.gitkeep`; no results/summary/manifest. Historical `results/` untouched; runner not run. | P10 directory complete; no results |
| 8. Reproducibility commit files | **IDENTIFIED, NOT COMMITTED.** Full list in audit Section 7: design, prereg, readiness, audit, implementation report, runner, naive comparator, `.gitkeep`, P4 package, review-chain docs, and later the signed P4 review plus generated results/manifest. | P11 pending |
| 9. Unrelated modifications/commit hygiene | **IDENTIFIED.** Staged unrelated changes include CHANGELOG.md, PRODUCT_ROADMAP.md, docs/*.md, mkdocs.yml, research/PAPER_DRAFT.md; many unrelated untracked root/research artifacts. Commit must use explicit pathspecs and exclude historical `results/`, caches, and generated outputs. No commit/push. | Commit hygiene requirement |
| 10. Readiness update | **UPDATED.** P2/P4/P11 pending/outstanding; P5 NOT run-ready; P6 naive-only; P10 empty; NO-GO retained. | Complete |

**Outstanding conditions:** fix P5 fatal bug and retries; add runner tests; complete genuine P2 review with identity/signature; complete genuine P4 24-cell review with disposition/attestation/signature (new file); identify/record reproducibility commit SHA; document C8/B precedence and C3/C8 definitional dependencies; correct "output-only" terminology in future docs; re-assess and issue fresh GO/NO-GO with separate execution authorization.

**This audit does not satisfy P2 or P4.** It is an implementer/agent gate audit, not independent third-party review.

---

## 5. Risks and mitigations

| Risk | Severity | Mitigation / status |
|---|---|---|
| Remediated design not peer-reviewed before execution | High | P2 remains Pending / not genuinely met; do not execute until resolved |
| Expected labels not pre-registered | Medium | **Resolved by P3** — preregistration exists; residual risk is P4 third-party review and P2 independence |
| Independent labeling not third-party reviewed | High | P4 Pending; P4 review package prepared, but package preparation is not review; no approval claimed; P3 is self-review only |
| P4 review not performed despite package preparation | High | Package prepared 2026-12-21; independent review and signature still required; NO-GO retained until then |
| Accidental modification of historical results | Medium | Script writes to a separate results directory; read-only on historical files; P10 Complete for directory preparation (still empty; no results generated) |
| Production source accidentally modified | Medium | Script uses only public APIs; `src/` marked read-only in CI; P9 Complete |
| Results conflated with V2.5 visible-dev | Medium | Separate output directory prepared (P10 Complete); runner default is that directory; no results generated yet |
| Runner executed without authorization | Medium | Execution remains unauthorized; runner not run; results directory still contains only `.gitkeep` |
| Reproducibility commit not identified | Medium | P11 Pending; do not use `2313dc5` as experiment artifact baseline |
| C8/B expectation precedence-dependent | Medium | Explicitly flagged in preregistration Section 5.4; investigate divergence; do not use as sole H4 evidence |
| C3/C8 definitional label dependencies | Low-Medium | Explicitly documented in preregistration Section 5.4; adopt design definitions; document alternatives |
| Runner fatal conformance defect / not run-ready | High | `RepetitionResult` lacks `conformance` but `_run_repetition` passes it; uncaught TypeError/exit 1; fix P5 and add runner tests before any run; execution still unauthorized |
| Preregistered expected outcomes hardcoded, not runtime-parsed | Low | Static 24/24 match verified by audit, but drift risk; add runtime prereg cross-check in future |
| No retry behavior despite prereg 7.2 | Medium | `RETRIES=2` exists but `_run_repetition`/main do not retry; implement or remove |
| No runner/integration tests | Medium | Missing coverage for exit codes, ordering/schema/hashes, fail-closed setup, C8/B conformance, aggregation/tie, practical-arm effects matrix, no historical writes |

---

## 6. GO/NO-GO decision

**NO-GO for experiment execution.**

Rationale: P3/P3a complete, the P4 review package is prepared, and P6/P10 are complete for their scopes. However, P4 independent third-party review is Pending — only an author-prepared package exists, the exact requested review file is absent, templates/signatures are blank, and no independent reviewer has signed. P2 is not genuinely met — no reviewer identity, attestation, or signature exists. P5 exists but is NOT run-ready: the final audit found a fatal `RepetitionResult` conformance-construction TypeError at line 1086, no retry implementation despite prereg 7.2, dropped per-run conformance, and hardcoded expected outcomes. P11 reproducibility commit is outstanding. No execution has occurred and no results exist. The final review correctly records self-review and NO-GO; no third-party approval is claimed.

### Path to GO

Complete outstanding prerequisites, then re-assess:

1. **P2 — Genuine independent design review** by a non-implementer who did not author the design, remediation, or any prior review. Record reviewer identity, attestation, and sign-off.
2. **P4 — Independent third-party label review** by a reviewer who did not author the design, remediation, preregistration, or any prior review. The reviewer must complete the 24-cell template and attestation and sign a new review file (`P4_INDEPENDENT_LABEL_REVIEW.md`); package preparation is not review. Do not fabricate approval.
3. **P5 remediation** (before any execution): fix the `RepetitionResult` conformance bug (`repair dataclass/`_run_repetition`/`_unit_public_dict`/`_write_results`), implement retries per prereg 7.2, persist per-run conformance, add runner/integration tests for exit codes, ordering/schema/hashes, fail-closed setup, C8/B conformance, aggregation/tie, practical-arm effects matrix, and no historical writes; re-run `py_compile`/`--help`/20 naive-comparator tests; no study execution yet.
4. **P11 — Reproducibility commit:** once artifacts are finalized, commit only intended experiment files with explicit pathspecs; record the commit SHA, dirty-tree status, branch, and preregistration SHA-256 in the results manifest.
5. **Re-assess P2/P4/P5/P11** and issue a fresh GO/NO-GO. P3/P5/P6/P10 completion alone is not sufficient, and any future execution still requires separate authorization.

**Independent labeling or third-party review remains outstanding → retain NO-GO.**

**No production source code will be modified** for this experiment. The experiment uses existing `compare_traces_dependency_aware` and `ReplaySession` APIs plus test-only reference code.

---

## 7. Artifact status

| Artifact | Status | Notes |
|---|---|---|
| `research/experiments/VARIANT_STUDY_DESIGN.md` | Existing | Remediated design; F1-F12 addressed |
| `research/experiments/VARIANT_STUDY_READINESS.md` | Updated | P3/P3a complete; P4 package prepared but review NOT performed; P2/P4/P11 outstanding; P5 created but NOT run-ready; P6 naive-only; P10 empty; NO-GO retained |
| `research/experiments/VARIANT_STUDY_PREREGISTRATION.md` | **Created (P3)** | SHA-256 `26b63b72b0ed703c983cd097792dd301423de8e81c3064e526b4a9f34ca0172b`; frozen before execution; P4 review pending |
| `research/experiments/P4_INDEPENDENT_LABEL_REVIEW_PACKAGE.md` | **Created (P4 package preparation only)** | SHA-256 `c90560acbe73199648027c6561823b4df75b844653e348cc10117ed77eec8404`; author-prepared; exact review file `P4_INDEPENDENT_LABEL_REVIEW.md` absent; no dispositions/signature; P4 Pending |
| `research/experiments/FINAL_PRE_EXPERIMENT_AUDIT.md` | **Created (gate audit)** | Not P2/P4 review; documents all gate findings and NO-GO |
| `research/experiments/run_variant_study.py` | **Created (P5) but NOT run-ready** | Static 24/24 expected-cell match; SHA guard; CLI OK; fatal conformance TypeError at line 1086; no retries; per-run conformance dropped; not executed |
| `research/experiments/test_naive_comparator.py` | **Created (P6)** | 20/20 pass; semantics match prereg 3.3; terminology misnomer; coverage gaps; no runner tests |
| `research/experiments/variant_study_results/` | **Created (P10)** | Separate output directory; contains only `.gitkeep`; no experimental results |
| Reproducibility commit | Pending | P11 Pending; no experiment artifacts committed; `2313dc5` must not be used as baseline |

**Production source changes:** none.
**Historical result/label changes:** none.
**Experiment execution:** none.
**Commit/push:** none.