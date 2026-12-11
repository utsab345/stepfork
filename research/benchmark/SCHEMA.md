# Benchmark Schema (Phase 2 Pilot)

**Status:** draft schema for maintainer-authored pilot tasks pending independent review.  
**Version:** `stepfork-research-benchmark/v1`

## Design principles

- Ground-truth behavioral specifications are written independently of recorded traces.
- A recorded trace is an observation artifact, not a correctness oracle.
- Every case is executable with deterministic local fixtures and mock tools.
- Variants are runnable Python implementation functions (not JSON trace edits).
- Provenance and review status are explicit.

## Directory layout

```
research/benchmark/
  SCHEMA.md
  REVIEW_GUIDELINES.md
  manifest.json
  tasks/<task_id>.json
  fixtures/<domain>/...              # deterministic local data used by cases
  cases/<domain>/<task_id>/case.py   # executable reference/buggy/benign variants
```

## Task JSON schema (v1)

Required top-level fields:

| Field | Type | Description |
|---|---|---|
| `schema_version` | string | Must be `stepfork-research-benchmark/v1` |
| `task_id` | string | Stable unique ID (`<domain>.<slug>.v1`) |
| `domain` | string | Domain name |
| `title` | string | Short title |
| `description` | string | Task intent/context |
| `specification` | object | Independent behavioral spec (see below) |
| `implementation` | object | Case module/callable reference |
| `variants` | object | `reference`, `buggy[]`, `benign[]` |
| `ground_truth` | object | Label rationale and expected oracle outcomes |
| `provenance` | object | Authorship/review/license |
| `fixtures` | object | Fixture paths and hashes |
| `reproduction` | object | How to run |

### `specification`
- `source`: `"maintainer_authored_spec"` (pilot). Must not be `"derived_from_trace"`.
- `independent_of_trace`: boolean, must be true.
- `required_behaviors`: string[]
- `forbidden_behaviors`: string[]
- `required_tool_interactions`: list of `{name, required, constraints}` (constraints are declarative)
- `output_contract`: object describing accepted output shape/values/normalization
- `allowed_output_variants`: description of benign output variation allowed
- `error_contract`: expected error behavior (or `no_error`)
- `state_contract`: expected state changes (optional)
- `oracle_notes`: what a spec-derived oracle should check

### `implementation`
- `module`: Python module path relative to repo root (e.g. `research.benchmark.cases...`)
- `entrypoint`: callable name returning case object / used by harness
- `reference_callable`: `reference`
- `buggy_callables`: list
- `benign_callables`: list

### variant entry
- `id`: stable variant id
- `kind`: `reference|buggy|benign`
- `callable`: function name in case module
- `label`: ground-truth label
- `rationale`: why variant is buggy/benign
- `expected_oracles`: optional per-oracle expectation metadata for sanity checks (not ground truth source)

### `ground_truth`
- `task_label_basis`: text
- `reference_is_spec_compliant`: true
- `buggy_variants_violate_spec`: list of variant IDs
- `benign_variants_preserve_spec`: list of variant IDs

### `provenance`
- `author`: maintainer identifier
- `created_at`: date
- `review_status`: `pending_independent_review` for pilot
- `reviewers`: []
- `license`: SPDX or text
- `notes`: must state maintainer-authored pilot / not independently validated

### `fixtures`
- `paths`: list of fixture files
- `sha256`: map path->hash
- `deterministic`: true

### `reproduction`
- `command`: canonical command
- `python`: version constraint
- `os_notes`: optional

## Invariants

- `specification.independent_of_trace == true`.
- No field may contain "derived from observed trace output" as the spec source.
- Every buggy/benign variant has a rationale and label.
- Fixture hashes match files.
- Case module is importable and exposes declared callables.
- Harness records actual observed output/trajectory; it does not overwrite labels with observed results.
