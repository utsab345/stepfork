# Independent Validation of Confirmatory Results

## Executive Summary

An independent stdlib-only audit was run with `python3 research/validation/audit_confirmatory.py`. The script wrote `research/validation/confirmatory_audit.json`. The final check counts are 56 VERIFIED, 6 PARTIAL, 6 MISMATCH, and 2 UNVERIFIABLE.

All six per-RQ aggregates are derivable from raw records and preregistered constants. Wilson intervals, exact McNemar tests, bootstrap median intervals, bundle hashes, artifact counts, figure files, figure PDF text, and almost all numeric paper claims verify. No blockers are present, no runs are silently excluded, and no timeout is observable.

Internal consistency is not clean. Six MISMATCH checks record four substantive semantic problems and one stale worktree hash issue, with the frozen-head check duplicating the worktree finding. The most important problem is that RQ1 drift entries are described as strict replay stability even though the harness counts them as instability under constructed drift. RQ3 compression is defined in the appendix as reduction over minimizable events, but the reported value is reduction over all events. RQ4 is said to use nine entrypoints per fixture, while each fixture has eight and nine is only the cross-fixture union. The appendix also reports a stale current worktree hash.

This audit preserved all existing files. The only new files are the audit script, the JSON result, and this report.

Status vocabulary used here: VERIFIED, PARTIAL, MISMATCH, UNVERIFIABLE.

## Verification Table

| Claim | Source artifact | Procedure | Status |
|---|---|---|---|
| baseline.release_identifiers: The preregistered release commit and version match the harness, environment, and summary artifacts | `research/experiments/preregistration.json`, `research/experiments/run_experiments.py`, `research/experiments/environment.json`, `research/experiments/results/aggregate/summary.json` | Compare literal identifiers across artifacts | VERIFIED |
| baseline.frozen_head: The frozen checkout HEAD is the release commit while the current worktree is divergent | Frozen checkout `.git/HEAD`, current `.git/HEAD`, `research/experiments/environment.json` | Read both repository HEAD values and compare them to the preregistered release commit | MISMATCH |
| baseline.frozen_python_and_module: The recorded interpreter and StepFork module originate in the frozen checkout | `research/experiments/environment.json`, frozen venv `.pth` files | Check recorded paths and editable install target under the frozen root | VERIFIED |
| baseline.subprocess_environment: Child processes prepend the experiments directory and filter the divergent source tree from PYTHONPATH | `research/experiments/run_experiments.py` | Inspect subprocess_environment source for path filtering and PYTHONPATH construction | VERIFIED |
| baseline.generated_tests: Generated regression tests resolve their import root to the experiments directory and use preregistered fixture entrypoints | `research/experiments/results/artifacts/tests/*.py` | Resolve each test IMPORT_ROOT expression statically and compare entrypoint names to preregistered labels | VERIFIED |
| baseline.no_live_network_static: The benchmark uses canned fixture bodies and no network client imports | `research/experiments/fixtures/*.py`, `research/experiments/results/aggregate/summary.json` | Scan fixture sources for network client tokens and compare summary notes and frozen-arm call counts | PARTIAL |
| baseline.preregistration_timing: Preregistration occurred before results were generated | `research/experiments/preregistration.json` | Look for an independent timestamp or ordering evidence outside the self-declared flag | UNVERIFIABLE |
| derivability.hashes: All bundle digests, event counts, fixture source digests, and manifest digest match the artifacts | `research/experiments/results/artifacts/hashes.json`, all 24 bundles, all 4 fixture sources | Recompute SHA256 digests and event counts independently from files | VERIFIED |
| derivability.artifact_counts: Artifact directory counts match the raw record counts and timing counts | artifacts directory, `recorded_bundles.json`, `rq6.json` | Count files by artifact class and compare to raw and aggregate counts | VERIFIED |
| derivability.raw_counts: Raw record counts match summary notes | summary plus all raw RQ files | Count raw records and compare to summary notes | VERIFIED |
| derivability.summary_supporting_files: Each supporting per-RQ aggregate equals the corresponding summary.rq object | `summary.json`, `rq1.json` through `rq6.json` | Compare supporting aggregate files to summary.rq entries | VERIFIED |
| derivability.blockers: No blockers are present in the summary or artifacts | `research/experiments/results/aggregate/summary.json` | Inspect blockers and completed_rqs | VERIFIED |
| derivability.rq1: RQ1 aggregate values are derivable from raw records and preregistered constants | `rq1.json`, `rq1_replay.json` | Recompute counts, Wilson intervals, exact McNemar results, and call counts | VERIFIED |
| derivability.rq2: RQ2 aggregate values are derivable from raw records and preregistered constants | `rq2.json`, `rq2_diffs.json` | Recompute classification metrics and Wilson intervals from constructed labels and flagged outcomes | VERIFIED |
| derivability.rq3: RQ3 aggregate values are derivable from raw records and preregistered constants | `rq3.json`, `rq3_minimization.json` | Recompute compression, preservation, replay attempts, and exact McNemar results | VERIFIED |
| derivability.rq4: RQ4 aggregate values are derivable from raw records and preregistered constants | `rq4.json`, `rq4_tests.json` | Recompute status, path, evidence, and invalid-run metrics | VERIFIED |
| derivability.rq5: RQ5 aggregate values are derivable from raw records and preregistered constants | `rq5.json`, `rq5_scores.json` | Recompute agreement, sensitivity, specificity, and exact McNemar results | VERIFIED |
| derivability.rq6: RQ6 aggregate values are derivable from raw records and preregistered constants | `rq6.json`, `rq6_overhead.json`, manifests | Recompute bootstrap intervals, budgets, median overhead, coverage, and storage | VERIFIED |
| figures.files_present: All five figures exist in PNG and PDF form | `research/paper/figures/*.png`, `research/paper/figures/*.pdf` | Check required file names | VERIFIED |
| figures.pdf_text_values: PDF text streams contain the numeric values and caveats derived from aggregates | all five PDF figures | Decompress PDF streams with zlib and search extracted text for aggregate-derived tokens | VERIFIED |
| figures.png_binary_regeneration_stdlib_scope: PNG and PDF files are byte-reproducible by the figure script | all figures plus `generate_figures.py` | Record digests and require renderer comparison outside the stdlib script | PARTIAL |
| figures.replay_label_semantics: The replay figure labels all plotted drift values as strict replay stability | `replay_stability.pdf`, `generate_figures.py`, `run_experiments.py` | Compare figure label and harness stability construction | MISMATCH |
| figures.live_call_note_scope: The replay figure note describes 141 calls as live/hybrid-arm calls | `replay_stability.pdf`, `run_experiments.py` | Compare note wording to the aggregate filter `mode != frozen` | PARTIAL |
| paper.method.preregistered_constants: Method states preregistered seeds, trials, Wilson z, bootstrap seed, and resamples | `main.tex`, `preregistration.json`, `run_experiments.py` | Locate the claim and compare each numeric token to derived artifacts | VERIFIED |
| paper.abstract.rq1_numbers: Abstract RQ1 numerical values match aggregates | `main.tex`, `rq1.json` | Locate the claim and compare each numeric token to derived artifacts | VERIFIED |
| paper.rq1.narrative: RQ1 narrative values match aggregates | `main.tex`, `rq1.json` | Locate the claim and compare each numeric token to derived artifacts | VERIFIED |
| paper.rq1.table.frozen: RQ1 table row for frozen matches aggregate interval | `main.tex`, `rq1.json` | Locate the claim and compare each numeric token to derived artifacts | VERIFIED |
| paper.rq1.table.live: RQ1 table row for live matches aggregate interval | `main.tex`, `rq1.json` | Locate the claim and compare each numeric token to derived artifacts | VERIFIED |
| paper.rq1.table.hybrid: RQ1 table row for hybrid matches aggregate interval | `main.tex`, `rq1.json` | Locate the claim and compare each numeric token to derived artifacts | VERIFIED |
| paper.rq1.table.live_drift: RQ1 table row for live_drift matches aggregate interval | `main.tex`, `rq1.json` | Locate the claim and compare each numeric token to derived artifacts | VERIFIED |
| paper.rq1.table.hybrid_drift: RQ1 table row for hybrid_drift matches aggregate interval | `main.tex`, `rq1.json` | Locate the claim and compare each numeric token to derived artifacts | VERIFIED |
| paper.rq1.caption: RQ1 table caption values match aggregates | `main.tex`, `rq1.json` | Locate the claim and compare each numeric token to derived artifacts | VERIFIED |
| paper.rq1.figure_caption: RQ1 figure caption values match aggregates | `main.tex`, `rq1.json`, `replay_stability.pdf` | Locate the claim and compare each numeric token to derived artifacts | VERIFIED |
| paper.rq2.narrative: RQ2 narrative values match aggregates | `main.tex`, `rq2.json` | Locate the claim and compare each numeric token to derived artifacts | VERIFIED |
| paper.rq3.narrative: RQ3 narrative values match aggregates | `main.tex`, `rq3.json` | Locate the claim and compare each numeric token to derived artifacts | VERIFIED |
| paper.rq4.narrative: RQ4 narrative values match aggregates | `main.tex`, `rq4.json` | Locate the claim and compare each numeric token to derived artifacts | VERIFIED |
| paper.rq5.narrative: RQ5 narrative values match aggregates | `main.tex`, `rq5.json` | Locate the claim and compare each numeric token to derived artifacts | VERIFIED |
| paper.rq6.narrative: RQ6 narrative values match aggregates | `main.tex`, `rq6.json` | Locate the claim and compare each numeric token to derived artifacts | VERIFIED |
| paper.rq6.table.baseline through scoring: RQ6 median rows match aggregates | `main.tex`, `rq6.json` | Locate each row and compare median token to aggregate | VERIFIED |
| paper.appendix.protocol: Appendix RQ1 protocol counts match preregistration and raw records | `appendix.tex`, `preregistration.json`, `rq1_replay.json` | Locate the claim and compare each numeric token to derived artifacts | VERIFIED |
| paper.appendix.rq2: Appendix RQ2 pair counts match raw records | `appendix.tex`, `rq2_diffs.json`, `rq2.json` | Locate the claim and compare each numeric token to derived artifacts | VERIFIED |
| paper.appendix.rq3: Appendix RQ3 numeric values match aggregates | `appendix.tex`, `rq3.json` | Locate the claim and compare each numeric token to derived artifacts | VERIFIED |
| paper.appendix.rq4: Appendix RQ4 numeric values match aggregates | `appendix.tex`, `rq4.json` | Locate the claim and compare each numeric token to derived artifacts | VERIFIED |
| paper.appendix.rq5: Appendix RQ5 conditions and agreement values match aggregates | `appendix.tex`, `rq5.json`, `manifests.json` | Locate the claim and compare each numeric token to derived artifacts | VERIFIED |
| paper.appendix.rq6: Appendix RQ6 budgets and constants match preregistration | `appendix.tex`, `preregistration.json`, `rq6.json` | Locate the claim and compare each numeric token to derived artifacts | VERIFIED |
| paper.appendix.integrity: Appendix integrity numbers match artifacts | `appendix.tex`, `hashes.json`, `manifests.json` | Locate the claim and compare each numeric token to derived artifacts | VERIFIED |
| paper.appendix.environment: Appendix environment values match recorded artifacts | `appendix.tex`, `environment.json`, `summary.json` | Locate the claim and compare each numeric token to derived artifacts | VERIFIED |
| paper.appendix.figure_script: Appendix figure script description matches source | `appendix.tex`, `generate_figures.py` | Locate the claim and compare each numeric token to derived artifacts | VERIFIED |
| paper.appendix.worktree: Appendix reports the current local worktree hash correctly | `appendix.tex`, `.git/HEAD` | Extract the 40-character hash from the appendix worktree line and compare it to current HEAD | MISMATCH |
| paper.rq1.drift_label_semantics: RQ1 drift entries are described as strict stability | `main.tex`, `replay_stability.pdf`, `run_experiments.py` | Compare cited lines to the harness construction that counts canon_equal false drifted records | MISMATCH |
| paper.rq3.compression_definition: Appendix defines reported compression as reduction over minimizable events | `appendix.tex`, `rq3.json`, `rq3_minimization.json`, `run_experiments.py` | Read the appendix definition and compare it to the raw field used for mean compression | MISMATCH |
| paper.rq4.entrypoint_count: Paper says RQ4 used nine entrypoints per fixture | `main.tex`, `appendix.tex`, `preregistration.json`, `rq4_tests.json` | Count preregistered labels per fixture and count raw RQ4 runs | MISMATCH |
| statistics.wilson: Wilson intervals are recomputed exactly with the preregistered z value | `preregistration.json`, `run_experiments.py`, `summary.json` | Reimplement the Wilson formula and compare all aggregate proportion entries | VERIFIED |
| statistics.mcnemar: Exact McNemar discordant counts and two-sided p values are recomputed from raw paired records | `run_experiments.py`, `summary.json`, RQ1, RQ3, and RQ5 raw records | Reimplement exact binomial tail calculation and compare all three paired results | VERIFIED |
| statistics.bootstrap: Bootstrap median intervals are reproducible with the preregistered seed and resample count | `preregistration.json`, `rq6_overhead.json`, `rq6.json` | Reimplement seeded resampling and compare stage intervals | VERIFIED |
| statistics.global_minimum: No global minimization optimum is claimed | `rq3.json`, `rq3_minimization.json`, `main.tex` | Check aggregate flag and determine whether raw records can establish a global optimum | UNVERIFIABLE |
| statistics.generalization: Intervals describe only this fixed deterministic benchmark | `main.tex`, `preregistration.json`, `summary.json` | Check explicit caveats, fixture count, repeated seeds, and summary note | PARTIAL |
| statistics.human_labels: No human labels were used | `preregistration.json`, `summary.json`, `manifests.json` | Check declared notes and inspect label construction sources | PARTIAL |
| statistics.uninstrumented_side_effects: Uninstrumented side effects are null rather than measured as zero | `rq6.json`, `main.tex`, `appendix.tex` | Compare aggregate null value and paper caveats | VERIFIED |
| handling.rq1_timeouts_and_exclusions: RQ1 retains all 102 records including divergent and incomplete drift records | `rq1_replay.json`, `rq1.json`, `summary.json` | Inspect error, complete, divergence, unconsumed, and policy fields and compare total count | VERIFIED |
| handling.rq4_timeout_invalid: RQ4 has no could_not_execute or invalid runs and all 24 runs are retained | `rq4_tests.json`, `rq4.json`, `run_experiments.py` | Inspect raw statuses, exit codes, invalid_run flags, and aggregate counts | VERIFIED |
| handling.rq5_exit_codes: RQ5 retains all 18 score records including expected nonzero exits | `rq5_scores.json`, `rq5.json`, artifact scores directory | Inspect exit codes, verdicts, and stderr for all score records | VERIFIED |
| handling.timeout_observability: No timeout occurred and timeout conditions are not silently excluded | `run_experiments.py`, `summary.json`, `rq4_tests.json`, `rq5_scores.json` | Inspect subprocess timeout branches, blockers, and complete raw counts | PARTIAL |
| labels.constructed_vs_outcome_derived: Constructed labels are separated from outcome-derived verdicts | `preregistration.json`, `manifests.json`, `rq4_tests.json`, `rq5_scores.json` | Compare preregistered labels and expected verdicts to observed statuses and verdicts | VERIFIED |

The full machine readable table, including expected and observed values, is in `research/validation/confirmatory_audit.json`.

## Baseline Isolation

The frozen checkout (a separate local clone; its machine-specific location is omitted) is at release commit `1e8aaf37b8aa382767664d3ce299eb222c8b7788`. The recorded version is `0.3.0`, and the recorded interpreter and editable module path are under that checkout. Child processes prepend `research/experiments` to `PYTHONPATH` and filter the divergent source-tree entry.

The current worktree HEAD is now `9c962dda97d7869e0f9080a424c68d0d4958be7b`. The paper reports `fe97f09b06fb5b059dd9556779c27c4e6398cd73`, so the appendix worktree hash and the frozen-head comparison are MISMATCH. The frozen results themselves remain tied to the release commit, not to the current worktree.

Static evidence shows canned fixture bodies, zero frozen-arm live-body calls, and no network client imports in fixture sources. Runtime absence of all network activity is PARTIAL because artifacts alone cannot prove it.

Preregistration timing is UNVERIFIABLE. The preregistration flag says results came later, but no independent timestamp or attestation was found.

## Aggregate Derivability

All six aggregates are VERIFIED as derivable from raw records and preregistered constants.

RQ1 was recomputed from 102 records. Frozen, live, and hybrid each produced 30/30 contract-stable trials. The 141 non-frozen live-body calls are the sum over records with `mode != frozen`. There are 3 divergences, 3 incomplete records with `ReplayMismatchError`, 0 policy errors, and 3 unconsumed calls.

RQ2 was recomputed over 21 trace pairs. Classification uses `failing_vs_v_` labels as violating and `fixed_vs_b_` labels as benign. `reference_pairs` contains only the 3 `failing_vs_fixed` pairs. Metrics are 12 true positives, 0 false positives, 6 true negatives, and 0 false negatives.

RQ3 was recomputed over 3 fixtures and 2 minimizers. Mean compression is 0.272727 with 84 versus 102 replay attempts. The minimizable-event compression is 0.333333, which is the basis of a mismatch with appendix wording.

RQ4 was recomputed over 24 pytest runs. Each fixture has 8 entrypoints. There are 0 `could_not_execute` outcomes, 0 invalid runs, 12/12 status matches, 12/12 expected-path matches, 13 runs with divergence evidence, 0 with policy evidence, and 0 live calls.

RQ5 was recomputed over 18 score records. Verdict agreement and pin agreement are each 18/18. Run-pinned sensitivity and requirement-aligned specificity are each 3/3. Exit codes are 9 zero, 6 one, and 3 two, with no stderr output.

RQ6 was recomputed over 7 stages. Bootstrap intervals match with seed `20261129` and 2000 resamples. Relative overhead is a ratio, not a percent. Budget status uses median <= budget. Boundary coverage is 9 matched of 9 declared boundaries. Uninstrumented side effects are null.

## Figure Consistency

All 5 PNG and PDF figure pairs exist. PDF text streams contain aggregate-derived intervals, counts, and caveats after whitespace and ligature normalization. The stdlib-only script cannot render matplotlib output, so byte reproducibility is PARTIAL inside the script. Separate manual regeneration produced byte-identical PNGs and identical PDF content streams, while PDF container bytes differ in metadata.

The replay figure labels all plotted drift values as strict replay stability. This is MISMATCH because the harness counts `live_drift` 6/6 and `hybrid_drift` 3/6 as unstable drifted records. The strict stability counts are 0/6 and 3/6 respectively.

The replay figure note says `live/hybrid-arm live-body calls: 141`. The total is correct, but the aggregate filters all non-frozen modes, including drift arms. This is PARTIAL because the wording is narrower than the measured scope.

## Paper Number Consistency

Numeric tokens in the abstract, main text, tables, captions, and appendix match the aggregates. This includes RQ1 intervals, RQ2 counts, RQ3 compression and replay attempts, RQ4 counts, RQ5 agreement values, RQ6 medians and budgets, hashes, environment values, and figure script description.

The semantic mismatches are listed under Unresolved Concerns. Numeric correctness does not remove those wording or definition problems.

## Label Construction

Constructed labels come from fixture rules and manifests. Outcome-derived results include pytest status, expected-path classification, scorer verdicts, pin sets, and divergence evidence. Preregistered expected verdicts are separated from observed RQ4 statuses and RQ5 verdicts. This check is VERIFIED.

## Timeout and Invalid Handling

RQ1 retains all 102 records. The 3 errors and 3 incomplete records are all live-drift `tool_amount` replays with `ReplayMismatchError`; they are included, not excluded. There are 0 policy errors.

RQ4 retains all 24 runs with exit codes 9 zero and 15 one, and no invalid runs. RQ5 retains all 18 score records. No timeout is observable in records or blockers, and no silent exclusion was found. Timeout observability is PARTIAL because raw artifacts have no explicit timeout field.

## Statistical Validity

Wilson intervals were reimplemented with z `1.959963984540054` and match all aggregate proportion entries. Exact McNemar tests were reimplemented with the two-sided binomial tail and match RQ1, RQ3, and RQ5. Bootstrap median intervals were reimplemented with seed `20261129` and 2000 resamples and match all RQ6 stages.

The no-global-minimum statement is UNVERIFIABLE because raw comparisons of two heuristics over three fixtures cannot establish a global optimum. Generalization is PARTIAL because the caveat is explicit but external validity is not established. Human-label absence is PARTIAL because artifacts consistently declare constructed labels but cannot prove external collection processes absent.

## Unresolved Concerns

1. MISMATCH: RQ1 drift entries are described as strict replay stability in `research/paper/main.tex` lines 24, 79, 92, and 101 and in the replay figure. The harness at `research/experiments/run_experiments.py:909-910` computes `unstable = [record for record in drifted if not record['canon_equal']]`. The plotted values 6/6 and 3/6 count instability under constructed drift.

2. MISMATCH: `research/paper/appendix.tex:17` says compression is reduction in minimizable events, but the reported 0.272727 is `(original_events - minimized_events) / original_events`. The minimizable-event basis is 0.333333.

3. MISMATCH: `research/paper/main.tex:69` and `research/paper/appendix.tex:21` say nine entrypoints per fixture. Each fixture has 8 entrypoints. Nine is the union across fixtures, and 24 equals 3 times 8.

4. MISMATCH: `research/paper/appendix.tex:135` reports current worktree `fe97f09b06fb5b059dd9556779c27c4e6398cd73`. Current HEAD is `9c962dda97d7869e0f9080a424c68d0d4958be7b`. The `baseline.frozen_head` check records the same stale hash issue.

5. PARTIAL: The replay figure's 141-call note is numerically correct but its wording says live/hybrid arms while the aggregate includes drift arms.

6. PARTIAL: PNGs are byte-identical on manual regeneration, and PDF content streams match, but PDF container bytes differ in metadata. A stdlib-only audit cannot render matplotlib output.

7. PARTIAL: Static no-network evidence and zero frozen live-body calls are consistent, but artifacts cannot establish runtime absence of all network activity.

8. PARTIAL: No explicit timeout field exists in raw artifacts, although no timeout occurred and blockers would record timeout failures.

9. PARTIAL: Generalization and human-label caveats are declared and consistent, but external validity and external label collection cannot be proven from these artifacts.

10. UNVERIFIABLE: Preregistration ordering has no independent timestamp or attestation.

11. UNVERIFIABLE: No global minimization optimum can be established from two heuristics over three fixtures.

## Post-Correction Verification

The findings above are the historical initial audit. The paper, figures, and reproducibility guide were then corrected, and a second stdlib-only verification was run with `python3 research/validation/audit_post_correction.py`. It wrote `research/validation/confirmatory_audit_post_correction.json`.

The post-correction result is 14 VERIFIED, 0 PARTIAL, 0 MISMATCH, and 0 UNVERIFIABLE.

Resolved corrections:

1. RQ1 drift semantics are corrected in the abstract, results, table, figure caption, appendix protocol, and correction list. Nondrift arms report strict contract stability. Drift arms report drift-induced canonical contract divergence, with strict contract stability under drift reported separately as 0/6 for `live_drift` and 3/6 for `hybrid_drift`.
2. The replay figure title, x-axis labels, and note were regenerated. The figure now says contract stability for nondrift arms, drift divergence for drift arms, and non-frozen arm live-body calls for the 141 aggregate.
3. The 141 live-body calls are described in the paper as all non-frozen arms including drift. The narrower live and hybrid only total of 120 is stated separately.
4. RQ3 compression is defined in the paper as all-event reduction. The value 0.272727 is the reported compression, and 0.333333 is explicitly identified as minimizable-event reduction.
5. RQ4 is corrected to 8 entrypoints per fixture, 9 in the cross-fixture union, and 24 runs total.
6. The paper and reproducibility guide no longer print a divergent worktree hash. They cite only release commit `1e8aaf37b8aa382767664d3ce299eb222c8b7788` and version `0.3.0`.
7. Paired McNemar tests with zero discordant pairs are reported as exact p=1.0 with undefined effect size.
8. Wilson and bootstrap intervals are described as descriptive for this fixed benchmark, and repeated trials are described as clustered within fixtures rather than independent agents.
9. The paper states that no global minimization optimum is established and that no single overall accuracy is computed.
10. The paper explicitly separates confirmatory and exploratory evidence and labels the new minimization and mutation studies as EXPLORATORY and NOT PREREGISTERED.
11. The paper chooses the integrated trace-to-regression-test workflow as the strongest defensible framing, while denying novelty, firstness, and superiority.

The remaining caveats are limitations of the evidence rather than arithmetic or wording mismatches. Confirmatory artifacts, preregistration, and raw records were not changed.
