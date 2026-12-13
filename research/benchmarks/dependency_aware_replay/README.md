# Dependency-aware replay benchmark

This separately identified exploratory benchmark asks whether dependency-aware
replay and comparison retain harmless call reordering without accepting orders
that violate declared dependencies. It is not part of the historical
Stepfork-Bench dataset.

## Protocol

Two deterministic three-call scenarios are recorded from the same local tools:

1. **Independent:** `read_alpha`, `read_beta`, and `read_gamma` declare reads of
   disjoint resources. All six permutations preserve every declared dependency.
2. **Dependent:** `write_record` writes `record`, `read_record` reads it, and
   `read_gamma` is independent. An explicit data edge also connects
   `write_record` to `read_record`. Only three of the six permutations preserve
   that edge.

For every permutation, the benchmark records a candidate trace and compares it
with the baseline in four ways:

- strict frozen replay,
- dependency-aware frozen replay,
- strict behavioral diff,
- dependency-aware comparison.

A retained order means replay reached completion with all recorded calls
consumed, or the comparison returned `equivalent=True`. Dependency-aware
metadata is written to both baseline and candidate sidecars. No network,
model, or external service is used.

## Results

`results.json` records the full matrix. Current deterministic run:

| Scenario | Strict replay | Dependency-aware replay | Strict diff | Dependency-aware diff |
|---|---:|---:|---:|---:|
| Independent, 6 permutations | 1/6 | 6/6 | 1/6 | 6/6 |
| Dependent, 6 permutations | 1/6 | 3/6 | 1/6 | 3/6 |

The dependency-aware dependent results were exactly the three linear
extensions of the declared edge:

```text
(write_record, read_record, read_gamma)
(write_record, read_gamma, read_record)
(read_gamma, write_record, read_record)
```

The three rejected orders placed `read_record` before `write_record` or moved
`read_record` ahead of it through another independent call.

## Interpretation

In this fixture, strict modes preserve only the recorded order. Dependency-aware
modes preserve every order proven independent and reject dependency-violating
orders. The benchmark does not measure production agents, does not discover
effects automatically, and does not test external side-effect correctness.
Permissions to reorder rest entirely on the declared metadata; incorrect
declarations will produce incorrect verdicts. It also does not test retry,
authorization, duplicate, or unknown-effect cases, which have separate unit
coverage.

## Reproduce

From the repository root:

```sh
uv run python -m research.benchmarks.dependency_aware_replay.runner
uv run pytest research/benchmarks/dependency_aware_replay/test_scenario.py -q
```

The runner writes `results.json` beside the script. The test suite uses
pytest-managed temporary directories and makes no network calls.
