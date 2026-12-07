# Blind mutation challenge format and workflow

## What “blind” means here

The current public 15-task runner is **not blind**. Its code, claims, fixtures, and mutations are all visible and authored by the maintainer. A new blind challenge must use role separation for a new task; running an existing public fixture cannot recover blinding.

This format separates the task contract from challenge submissions. It does not cryptographically prove that a contributor did not inspect public evaluator code. A truly blind round requires a challenge custodian to keep the task-specific scorer and outcome mapping private until submissions are frozen. Do not claim a round was blind based only on the self-reported fields.

## Roles

1. **Task author** writes the scenario, behavioral contract, baseline application, and acceptable alternatives.
2. **Independent reviewer** checks ambiguity, baseline validity, side effects, and alternative executions without seeing mutation results.
3. **Mutation author** receives the frozen contract, baseline API/trace, and submission template; does not receive task-specific evaluator code or hidden test cases. Attestations are self-reported.
4. **Challenge custodian** freezes hashes/timestamps, runs submissions in an isolated environment, adjudicates invalidity independently of whether a test kills the case, and publishes all outcomes.

For small projects, roles may be filled by volunteers, but no single person should be described as independent from their own work. Record overlaps explicitly.

## Submission package

Copy [`submission_template.json`](submission_template.json). Submit one JSON document per candidate change, or a single document with multiple `cases`. The package must include:

- stable task and submission IDs;
- contributor ID and explicit role/visibility attestation;
- change kind: `behavioral_mutation` or `benign_implementation_change`;
- a declarative fixture patch or a reproducible code-change reference in a separately reviewed repository;
- expected semantic outcome and rationale tied to named specification claims;
- an offline reproduction command and fixture hashes;
- author-asserted validity, which the custodian reviews independently.

Do not place executable Python, shell, or JavaScript in the JSON patch. Code-based submissions must be reviewed and run by the custodian with no credentials or network access. This repository's validator checks only package structure; it does not certify a mutant's truth, safety, or validity.

## Round procedure

1. Freeze the task contract, baseline hashes, allowed alternatives, and scoring interface before mutation work begins.
2. Give mutation authors only the frozen public packet and an API-compatible sandbox. Do not give them the task-specific scorer, mutation labels from other authors, or previous kill results.
3. Accept submissions under stable random IDs. Freeze submissions and expected outcomes before evaluation.
4. Have two reviewers independently classify each case as violating, satisfying, or invalid from the contract and resulting behavior. Resolve disagreement before opening strategy scores.
5. Run every strategy against all adjudicated cases using the same observation and oracle. Record invalid cases separately; never count invalid as killed.
6. Unblind task/evaluator mappings after results are locked. Publish role overlap, exclusions, raw outputs, config, tool versions, and the blinding limitations.

## Local format validation

```sh
uv run python research/stepfork_bench/challenge/validate_submission.py path/to/submission.json
```

The command reports structural validity only. A successful validation is not a benchmark score or independent review.
