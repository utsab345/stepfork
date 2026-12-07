# Stepfork-Bench pilot audit

Audit date: 2026-12-06. Audited files: `run.py`, `config.json`, and `results.json`.

## Findings and changes made

| Area | Finding in initial pilot | Current handling |
|---|---|---|
| Mutant selection | One first-generated mutant per class, with output path selection embedded in code and no versioned config. | `config.json` names the experiment, task, mutation kinds, and repeat counts; results include its SHA-256. Operator-specific target selection remains code and should be moved into task-level mutation annotations before expansion. |
| Mutation validity | The evaluator was called on mutated traces without structural/evidence validation. | Baseline and each mutant now pass `validate_trace(strict=True)` and `validate_evidence_manifest(..., verify_digests=True)` before scoring. Structural or evaluation failures are `invalid`, not kills. |
| Evidence fixture | Query evidence had a placeholder string (`sha256:query`) and no raw query for digest verification. | Query string and digest now use Stepfork's `query_digest`; digest verification runs before scoring. |
| Repeated outcomes | A caught exception could leave a previous successful outcome in place, and repeat disagreement was not detected. | Every fixed case runs the configured number of times. Any exception, incomplete repetition set, or inconsistent pass/fail result classifies that case as invalid. |
| Denominators | Frozen replay had no mutation observations, but its detection rate could read as zero. | Zero-denominator detection and false-negative rates serialize as JSON `null`. The replay control reports its own successful run count and timing. |
| Ground truth | Surviving trace mutations were not explicitly identified as false negatives relative to the task contract. | Mutations are labeled `spec_violation`; a surviving case is marked `false_negative: true`. This label is currently authored by the same benchmark author as the task and is not independently adjudicated. |
| Benign variant | One output field was removed to demonstrate run-pinned brittleness. | The variant is reported separately as a single false-positive control; it is not folded into mutation detection. |
| Timing | Twenty identical repetitions were reported with median only, and replay timing included trace creation. | Per-case medians and maxima are reported. Replay timing explicitly spans fixture bundle creation, load, replay, and completion verification. Repetitions measure local runtime variability only, not independent trials. |
| Reproducibility | Config version, revision, and source dirty state were implicit or absent. | Versioned config, config hash, revision, worktree state, Python/platform/processor/CPU count, and package version are serialized. The exact result JSON still varies in timing fields. |
| Independence | Task, claims, labels, trace, and runner were produced within one development effort. | The pilot is marked single-author and synthetic. No independent author or adjudicator is implied. |

## Circularity and hidden assumptions

All assertion strategies are encoded as `EvaluationSpec` instances and scored by the same `evaluate_observation` implementation. This is useful for measuring assertion-family behavior in Stepfork, but it is not an independent evaluator comparison. The task text, claim-pinned spec, mutation selection, and ground-truth labels are co-authored; the 6/6 result therefore describes consistency with this author's encoded oracle, not external specification validity.

The frozen replay control replays two saved tool calls whose decorated live implementations raise if invoked. It validates response substitution and cursor completion, not task success. Its mutation detection rate is undefined; it must not be placed in a detection-rate ranking.

Run-pinned checks are exact only for the fields listed in this pilot's spec. They do not pin every trace field. Claim-pinned checks also assert exact tool arguments and outputs here, so the difference between strategies is not solely “accident versus specification”; it includes retrieval requirements and the incidental `debug_ref` equality. Future task packages must expose each strategy's executable assertions and map each assertion to a claim before evaluation.

The six generated mutations are not six independent defects. They are transformations of one trace, and their outcomes are correlated. Repeating each evaluation 20 times does not increase the number of independent tasks. The pilot reports no confidence intervals and makes no population inference.

## Remaining audit limits

The runner validates structural trace properties and evidence digests but does not establish that every generated mutation represents a plausible production bug. Mutation operators can change a logged boundary result without executing a buggy agent. No external testing framework has been run on the same fixture. The task has no blinded authoring, independent oracle adjudication, or multi-task benign-alternative set. These are release-blocking requirements for a confirmatory benchmark, not silent assumptions.
