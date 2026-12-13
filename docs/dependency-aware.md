# Dependency-aware comparison (experimental)

Dependency-aware comparison is an opt-in alternative to strict behavioral diff
and strict replay. It accepts a reordered tool-call sequence only when declared
dependencies and tool effects prove the reordered calls are independent.
Strict comparison remains the default for `stepfork diff`, `stepfork replay`,
and the Python APIs.

The feature is deliberately fail-closed:

- It never infers a dependency from call IDs, tool names, timestamps, or the
  recorded order of unrelated calls.
- An undeclared, empty, partial, or `unknown` effect never proves
  independence. `ToolEffect()` is unknown; use `read_only=True` for an
  explicitly read-only operation or `complete=True` for a complete effects
  declaration.
- A write/read, write/write, or authorization conflict blocks reordering.
- If independence cannot be established, the result is `uncertain`, not
  passed.

## Sidecar metadata

Dependency metadata lives in an optional `dependencies.json` sidecar inside the
`.sftrace` bundle. The event schema is unchanged, so existing bundles keep
loading and strict workflows are unaffected.

```text
baseline.sftrace/
├── manifest.json
├── events.jsonl
├── redactions.json
├── integrity.json
└── dependencies.json   (optional)
```

Example:

```json
{
  "schema_version": "0.1",
  "tool_effects": {
    "search_flights": {
      "reads": ["flight-inventory"],
      "read_only": true
    },
    "book_flight": {
      "writes": ["booking-orders"],
      "external_side_effect": true,
      "idempotent": false,
      "complete": true
    }
  },
  "effects": {
    "evt_01HX...": {
      "reads": ["customer-profile"],
      "writes": ["draft-invoice"],
      "complete": true
    }
  },
  "retries": {
    "evt_01HY...": {"attempt": 2, "retry_of": "evt_01HX..."}
  },
  "dependencies": [
    {
      "source_call_id": "evt_01HX...",
      "target_call_id": "evt_01HZ...",
      "dependency_type": "data",
      "resource": "customer-profile"
    }
  ]
}
```

Fields:

| Field | Meaning |
|---|---|
| `effects` | Call-specific effects keyed by recorded call event ID. Takes precedence over `tool_effects`. |
| `tool_effects` | Tool-name defaults used when a call has no specific entry. |
| `retries` | Retry metadata keyed by a call event ID. `retry_of` is another call event ID in the same trace. |
| `dependencies` | Explicit happens-before edges between recorded call event IDs. |

`ToolEffect` fields:

| Field | Meaning |
|---|---|
| `reads` | Resource labels read by the call. |
| `writes` | Resource labels written by the call. |
| `external_side_effect` | The call reaches an external system. |
| `idempotent` | `true`, `false`, or `null` when the trace does not establish it. |
| `requires_authorization` | Resources that another call must write before this call. |
| `unknown` | Effects are not fully declared; independence cannot be assumed. |
| `complete` | The read, write, external-effect, and authorization fields form a complete declaration. |
| `read_only` | Explicitly declares no writes, external side effects, or authorization requirements. |

Dependency types are `data`, `shared_state`, `authorization`, and `explicit`.
Explicit edges are trusted declarations. Effect-derived edges are conservative
consequences of declared writes, reads, and authorization requirements.

For comparison, the baseline sidecar defines established constraints.
Candidate effects are matched by candidate call ID and reconciled with baseline
effects. Reads, writes, external side effects, and authorization requirements
are monotonic constraints: either side can add a constraint, but candidate
omissions never remove one. Explicitly conflicting declarations are diagnosed,
and the conservative union is used. Idempotency is checked separately: a
non-idempotent declaration on either side is retained; retry safety is
established only when each side explicitly declares `idempotent: true` or
`read_only: true`.
Missing or partial baseline effects cannot be made complete by candidate
metadata, and missing candidate metadata leaves baseline constraints intact.
Candidate dependency edges are mapped to matched baseline calls and checked
alongside the baseline graph; an edge to an unmatched call is rejected.

Writing the sidecar through `write_dependency_metadata()` refreshes
`integrity.json`. Dependency metadata is checked against the bundle's recorded
SHA-256 digests before comparison or replay. A missing integrity record is
treated as legacy and rejected by default; `--allow-unverified-dependency-metadata`
is an explicit opt-in for trusted legacy bundles only. The option never
overrides a digest mismatch or malformed integrity record.

The digest detects edits relative to an integrity record that is itself
trusted. `integrity.json` is not signed: an actor able to rewrite both the
sidecar and integrity record can replace the declarations. This mechanism does
not authenticate trace authors or prove that the original declarations were
complete.

## Comparison statuses

| Status | Meaning |
|---|---|
| `passed` | All calls matched and every reordering was proven independent. |
| `failed` | A dependency edge, side-effect conflict, duplicate, retry, missing call, unexpected call, changed behavior, or invalid graph was detected. |
| `uncertain` | A reordering or retry could not be proven safe from the available declarations. |

`stepfork diff --comparison dependency-aware` exits `0` for `passed`, `1` for
`failed` or `uncertain`, and `2` for unreadable input or invalid metadata.
`--json` emits a machine-readable `DependencyComparisonResult`.

```bash
stepfork diff baseline.sftrace candidate.sftrace --comparison dependency-aware
stepfork diff baseline.sftrace candidate.sftrace \
  --comparison dependency-aware --json
```

Python API:

```python
from stepfork.dependency import compare_traces_dependency_aware

result = compare_traces_dependency_aware(
    "baseline.sftrace",
    "candidate.sftrace",
)
if result.status.value != "passed":
    print(result.format_diagnostics())
```

You can also pass `Trace` objects plus `baseline_metadata` and
`candidate_metadata` explicitly. Supplying metadata directly bypasses
sidecar-loading integrity checks; callers are responsible for its provenance.

## Retry and duplicate handling

Retries are classified only from explicit `retries` metadata and declared tool
effects:

- A retry or duplicate of a read-only or `idempotent: true` call is allowed.
- A retry or duplicate of a declared non-idempotent call fails.
- Missing idempotency information produces `uncertain`.
- A retry with changed arguments fails.
- A declared retry that cannot be tied to a recorded call produces `uncertain`.

Replay never executes a duplicate side effect in frozen mode, but the
comparison still refuses to call an unverifiable retry safe.

## Dependency-aware replay

Dependency-aware replay is available only for `mode="frozen"`:

```bash
stepfork replay failure.sftrace \
  --entrypoint mypkg.agent:run \
  --comparison dependency-aware
```

When the bundle contains `dependencies.json`, replay can consume recorded calls
out of order only when all of their graph predecessors are already consumed and
every skipped call is proven independent. A violated or unprovable dependency
raises `ReplayDependencyError`. Missing calls still fail `verify_complete()`,
and extra calls still raise `ReplayExhaustedError`.

Python API:

```python
from stepfork import ReplaySession

with ReplaySession.from_trace(
    "failure.sftrace",
    comparison="dependency-aware",
) as replay:
    run_agent()
    replay.verify_complete()
```

`comparison="dependency-aware"` is rejected for `live` and `hybrid` replay.
Those modes need stricter execution-order matching.

## Limits

- Declared effects describe intended resource use; they do not prove that a
  real-world action is reversible, correctly authorized, or externally safe.
- The comparison does not infer intent, read function bodies, inspect network
  traffic, or learn effects automatically.
- Unknown effects intentionally block reordering. Missing fields are unknown,
  not empty sets; add complete declarations only when they are accurate.
- `external_side_effect` is conservative. To establish isolation, an external
  operation must declare its write/effect resources; read labels alone are not
  evidence of an isolated external target.
- Legacy sidecars with no integrity record are never silently upgraded to
  complete or read-only effects. Their omitted fields remain unknown.
- Dependency-aware replay rejects declared edges to calls hidden inside frozen
  nested calls rather than silently dropping those edges.
- Stepfork verifies declared causal constraints. It does not automatically
  discover all hidden dependencies or guarantee semantic independence across
  arbitrary external systems.

## Benchmark versions

The original V1 benchmark retains its historical fixtures, task definitions,
results, and report. V1's partial effect declarations are unknown under current
semantics, so its historical reorder-acceptance counts are not reproduced.
Benchmark V2 uses complete explicit effects where known and separately tests
unknown, partial, tampered, and legacy metadata. Its fixtures and exploratory
results are documented in
[V2 benchmark README](https://github.com/utsab345/stepfork/tree/main/research/benchmarks/dependency_aware_replay_v2/README.md).
