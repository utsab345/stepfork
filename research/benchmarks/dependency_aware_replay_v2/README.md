# Dependency-aware replay benchmark V2

V2 is a separate, exploratory evaluation of the hardened declared-effect
checker. It records local deterministic traces, exhaustively enumerates small
operation orders, and compares hand-written fixture ground truth with strict
sequential replay and dependency-aware replay/comparison. It does not establish
semantic independence for arbitrary tools or external systems.

## V1 compatibility and historical evidence

V1 (`research/benchmarks/dependency_aware_replay/`) is retained unchanged as
historical evidence: its original fixtures, task definitions, README,
`VALIDATION.md`, and `results.json` remain as recorded. Its effect declarations
omit `complete=True` and `read_only=True`; under hardened semantics those
partial declarations are unknown, so V1's former 6/6 and 3/6 reordered
acceptance claims are not reproduced. The V1 assertion tests now verify this
fail-closed behavior; they do not rewrite the saved historical result.

Reproduce the stored V1 results alongside a safe rerun of its fixtures without
writing into the V1 directory:

```sh
uv run python -m research.benchmarks.dependency_aware_replay_v2.reproduce_v1
```

Do not invoke the V1 `runner` when preserving `results.json`: that historical
runner writes to the V1 result path.

## Independent ground truth and fixture matrix

The valid/invalid interleavings below are manually specified in
`fixtures.py`; they are not generated from Stepfork's comparator. Every
declared operation in A-F has complete effects. H intentionally has explicit
unknown/partial declarations; J intentionally has no effect sidecar to model
legacy missing metadata.

| Fixture | Intended operations and declarations | Required edges | Valid orders | Invalid orders and expected outcome |
|---|---|---|---|---|
| A | Three read-only reads of `catalog:red`, `catalog:blue`, `catalog:green`. | None. | All six permutations. Comparison passes; strict replay accepts only baseline order. | None. |
| B | Three complete, idempotent writes to separate `store:customer`, `store:inventory`, `store:audit` resources. | None. | All six permutations. Comparison passes; strict replay accepts only baseline order. | None. |
| C | `produce_record` writes `record:r-1`; `consume_record` reads it; `read_clock` reads an unrelated fixed clock. | `produce_record -> consume_record` (`data`). | `(produce, consume, clock)`, `(produce, clock, consume)`, `(clock, produce, consume)`. | The other three permutations; comparison fails the dependency. |
| D | Complete write and read of `account:1`. | `write_account -> read_account` (`shared_state`), also implied by effects. | `(write_account, read_account)`. | Reverse order; comparison fails. |
| E | Two complete writes to `ledger:1`, with debit before credit declared by the fixture. | `debit_ledger -> credit_ledger` (`shared_state`). | `(debit_ledger, credit_ledger)`. | Reverse order; comparison fails. |
| F | Approval writes `auth:transfer-1`; external non-idempotent transfer requires that authorization and writes `payment:transfer-1`. | `approve_transfer -> execute_transfer` (`authorization`). | `(approve_transfer, execute_transfer)`. | Reverse order; comparison fails. |
| G | `send_notice` writes `external:notice-outbox`, is external, complete, and non-idempotent. Compare one baseline send with an unannotated duplicate and with an explicit retry. | Retry metadata points to the first recorded send; it cannot override non-idempotency. | No duplicate or retry candidate is valid. | Both comparisons fail; strict and dependency-aware replay reject the extra call. |
| H | `unknown_lookup` explicitly has unknown effects; `partial_lookup` names a read but omits completeness. | None. | Only recorded order is replayable. | Reverse order is `uncertain` and rejected; absence of conflicts is not evidence. |
| I | `tamper_source` reads `tamper:source`; `tamper_target` reads `tamper:target`; both are explicitly read-only. The serialized edge is removed after integrity recording. | `tamper_source -> tamper_target` (`data`, resource `tamper:edge`) before tampering. | No dependency-aware acceptance from a tampered bundle. Strict replay of the original sequential order remains unaffected. | Sidecar integrity mismatch; dependency-aware replay/comparison reject before using the graph. |
| J | Two recorded legacy calls with no dependency sidecar or effect declarations. | None available. | Only recorded order. | Reverse order is `uncertain` and rejected. |

The permutation matrix has 28 cases: A-C have six orders each; D-F, H, and J
have two each. G adds two adversarial cases (duplicate and retry), and I adds
one tamper case, for 31 total. The ground-truth oracle expects 20
dependency-aware accepts and 11 rejects.

## Measures

The runner reports:

- strict and dependency-aware sequential replay acceptance,
- dependency-aware comparison status,
- harmless reorder retention and declared-edge violation detection,
- unknown/partial-effect conservatism,
- duplicate non-idempotent operation detection,
- dependency-sidecar tamper detection,
- false-positive and false-negative counts/rates against the fixture oracle,
- mean local replay time per attempt for strict and dependency-aware modes.

The oracle represents the fixture's explicitly documented contract, not an
independent external-state oracle. Runtime measurements are small local
microbenchmarks and are exploratory; they are not production performance
claims.

## Reproducible commands

```sh
uv run python -m research.benchmarks.dependency_aware_replay_v2.runner
uv run pytest research/benchmarks/dependency_aware_replay_v2/test_benchmark.py -q
uv run python -m research.benchmarks.dependency_aware_replay_v2.reproduce_v1
```

V2 writes only its own `results.json`. The V1 results and historical report are
not overwritten. The full V2 matrix and runtime measurements are exploratory
results and should not be presented as confirmatory evidence.
