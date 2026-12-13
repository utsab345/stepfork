# Dependency-aware replay validation

Validated locally on 2026-12-13 with the repository virtualenv.

## Commands and results

```text
.venv/bin/python -m pytest -q
1021 passed in 84.82s

.venv/bin/mypy src/stepfork
Success: no issues found in 89 source files

.venv/bin/ruff check src/stepfork/dependency src/stepfork/cli/diff.py \
  src/stepfork/cli/replay.py src/stepfork/replay/session.py \
  src/stepfork/replay/exceptions.py src/stepfork/trace/storage.py \
  src/stepfork/trace/integrity.py tests/unit/test_dependency_*.py \
  tests/unit/test_replay_dependency.py tests/unit/test_cli_diff_dependency.py \
  tests/property/test_dependency_properties.py \
  research/benchmarks/dependency_aware_replay
All checks passed.

.venv/bin/mkdocs build --strict -d /tmp/stepfork-site
Documentation built in 1.09 seconds
```

The repository-wide `ruff check src tests` still reports the pre-existing 16
errors under untracked `tests/research/*`; no new file listed above has a lint
error.

## Benchmark

```text
.venv/bin/python -m research.benchmarks.dependency_aware_replay.runner
independent: strict replay 1/6, dependency replay 6/6, strict diff 1/6, dependency diff 6/6
dependent: strict replay 1/6, dependency replay 3/6, strict diff 1/6, dependency diff 3/6
```

These are deterministic fixture results, not production-agent measurements.
The full matrix is in `results.json`.

## Coverage summary

New tests cover:

- model validation and conservative `read_only` semantics,
- graph construction, deduplication, cycles, and baseline-order violations,
- metadata sidecar round-trip, references, and integrity coverage,
- comparison fixtures for independent, data, shared-state, authorization,
  duplicate, retry, changed, missing, unexpected, and unknown-effect cases,
- dependency-aware frozen replay, strict-mode rejection, unknown effects, and
  completion checks,
- CLI diff output, JSON, exit codes, and replay flags,
- property tests for permutation acceptance and dependency-chain ordering.

## Limitations

- No production or external-service benchmark was run.
- Effects are declaration-driven; the implementation does not inspect tool
  bodies or learn dependencies.
- Replay support is frozen-only.
- The benchmark does not cover external side-effect correctness, authorization
  policy correctness, or retry semantics.
- Results are maintainer-run and not independently reviewed.
