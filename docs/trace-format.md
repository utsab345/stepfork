# Stepfork Trace Format

Stepfork stores traces as UTF-8 directory bundles with the `.sftrace` suffix.
The v0.1 layout is:

```text
example.sftrace/
├── manifest.json
├── events.jsonl
├── redactions.json
├── fork.json          (only for a bundle produced by `stepfork fork`)
├── evidence.json      (optional retrieval and node-context evidence)
├── dependencies.json  (optional dependency and tool-effect metadata)
└── integrity.json
```

`integrity.json` was added after the initial v0.1 storage work. Older bundles
without it remain loadable but are reported as `unverified_legacy`. `fork.json`
was added the same way: it is present only on a bundle written by a fork, and a
bundle without it loads and verifies exactly as before, so no schema version
change was needed.

## Manifest

`manifest.json` contains bundle-level metadata:

- `format`: always `stepfork`
- `schema_version`: currently `0.1`
- `run_id`
- `agent_name`
- `created_at`
- `status`: `running`, `completed`, or `failed`
- `failure`: required for failed runs
- `environment`
- `totals`

## Events

`events.jsonl` stores one complete JSON event per non-blank line. Blank lines
are invalid. Event order is significant and preserved by `Trace.load()`.

Supported event types:

- `run_start`
- `llm_request`
- `llm_response`
- `tool_call`
- `tool_result`
- `state_change`
- `error`
- `run_end`

Events share structural fields such as `id`, `run_id`, `parent_id`, `step`,
`timestamp`, `status`, and `replay_policy`. Payload hashes are stored in
`input_hash` and `output_hash` where applicable.

`input_hash` and `output_hash` are SHA-256 digests over Stepfork's canonical
JSON profile after redaction has been applied. During replay, dependency
inputs are re-normalized, redacted, canonicalized, and compared against the
recording. For LLM requests this means prompt payload changes, model changes,
and provider changes are treated as replay divergence.

## Redactions

`redactions.json` stores non-secret metadata describing redactions:

```json
{
  "schema_version": "0.1",
  "entries": [
    {
      "event_id": "evt_002",
      "path": "/input/api_key",
      "reason": "sensitive_key",
      "replacement": "[REDACTED]"
    }
  ]
}
```

Paths use JSON Pointer escaping for `~` and `/`. Redaction metadata must never
store original secrets, reversible encodings, or hashes of secret values.

## Retrieval and node evidence

`evidence.json` is an optional sidecar for retrieval and node-context
observations. It does not change trace schema `0.1`, and bundles without it keep
loading, validating, replaying, forking, and exporting as before.

```json
{
  "evidence_schema_version": "0.1",
  "records": [
    {
      "evidence_id": "evd_retrieval_...",
      "kind": "retrieval",
      "run_id": "run_...",
      "event_id": "evt_tool_call",
      "node_execution_id": "nex_...",
      "capture_mode": "digests",
      "query": {"query_digest": "sha256..."},
      "results": {
        "results_digest": "sha256...",
        "items": [{"item_digest": "sha256...", "rank": 1, "score": 0.83}]
      },
      "items": [
        {
          "item_digest": "sha256...",
          "source_id": "kb",
          "document_id": "doc-1",
          "chunk_id": "chunk-7",
          "version": "v3",
          "content_digest": "sha256..."
        }
      ]
    },
    {
      "evidence_id": "evd_context_...",
      "kind": "context",
      "run_id": "run_...",
      "node_execution_id": "nex_...",
      "parent_node_execution_id": "nex_parent",
      "node_path": ["graph", "retrieve"],
      "started_at": "2026-01-01T00:00:00Z",
      "status": "ok",
      "input_state_digest": "sha256...",
      "assembled_context_digest": "sha256...",
      "output_state_digest": "sha256...",
      "source_event_ids": ["evt_tool_call", "evt_llm_request"],
      "retrieval_evidence_ids": ["evd_retrieval_..."]
    }
  ]
}
```

`event_id` correlates a boundary event; `node_execution_id` identifies one node
execution instance, never a node name or step number. `parent_node_execution_id`
is causal parent linkage only. Names and `node_path` are display hints and are
never unique identities. `source_event_ids` and `retrieval_evidence_ids` are
explicit scope associations; Stepfork does not infer them from names or steps.

Capture modes are `metadata`, `digests` (default), `redacted`, and `full`.
Raw query, content, and context values are persisted only for `redacted` and
`full`; `metadata` rejects raw payloads. Redaction runs before canonicalization,
digest computation, and persistence. Oversized captures are explicitly marked
`truncated` rather than silently dropped. Unknown fields and unknown kinds are
rejected by readers.

All digests are lowercase SHA-256 hex over canonical JSON
(`stepfork-json-v0.1`: sorted keys, compact separators, UTF-8, no NaN or
Infinity). `query_digest`, `content_digest`, `item_digest`, `results_digest`,
`node_state_digest`, and `assembled_context_digest` are separate observations.
`item_digest` excludes rank, score, and list position; `results_digest` is
order-sensitive. SHA-256 is a fingerprint, not anonymization or encryption:
low-entropy queries and document IDs remain sensitive metadata.

Evidence records carry no fork provenance fields. Forks copy event-referenced
records only when their referenced events survive; node-only records with no
event reference are retained. Forks normalize `run_id` to the fork bundle and
preserve evidence IDs, node execution IDs, and digests. Override status is
joined from `fork.json` at reporting time; historical evidence is never rewritten.

## Fork provenance

`fork.json` is an optional sidecar that records fork provenance. It does not
change trace schema `0.1`. New writers emit fork provenance schema version `2`:

```json
{
  "schema_version": 2,
  "fork_info": {
    "parent_trace_path": "run.sftrace",
    "parent_run_id": "run_01J...",
    "parent_bundle_digest": "sha256...",
    "fork_point_event_id": "evt_003",
    "fork_point_step": 3,
    "fork_timestamp": "2025-01-01T00:00:00Z",
    "overrides_applied": 1
  },
  "override_records": [
    {
      "event_id": "evt_002",
      "step": 2,
      "kind": "tool_result",
      "label": "search",
      "original_input_digest": "sha256...",
      "original_output_digest": "sha256...",
      "replacement_output_digest": "sha256..."
    }
  ]
}
```

Digests are SHA-256 hex digests of canonicalized, redacted JSON values. They are
deterministic and exclude host paths, memory addresses, and timestamps.
`parent_bundle_digest` uses the same canonical bundle digest as export receipts:
SHA-256 over bundle files in sorted relative-path order, hashing
`relative_path + NUL + file_sha256 + newline` for each file.

When loading provenance, Stepfork may verify `parent_bundle_digest` against a
locally available parent bundle resolved through a safe supported local path
hint. Outcomes are `verified`, `mismatch`, `unavailable`, `legacy`, or
`not_applicable`. `mismatch` is not the same as `unavailable`; a missing parent
bundle is unavailable, while a present local bundle with a different digest is a
mismatch. Mismatch invalidates trust in the parent reference for replay evidence
and is reported as unavailable evidence with `parent_bundle_digest_mismatch`;
it does not prove child event corruption and is not cryptographic authenticity.

Legacy sidecars with `{fork_info, overridden_event_ids}` remain readable; missing
detailed digests and parent-digest verification are reported as legacy/unavailable,
not fabricated. Unsupported or malformed provenance fails explicitly.

## Dependency metadata

`dependencies.json` is an optional sidecar for dependency-aware comparison and
replay. It does not change trace schema `0.1`, and bundles without it keep
loading and replaying with strict call-order semantics.

```json
{
  "schema_version": "0.1",
  "tool_effects": {
    "search": {"reads": ["catalog"]}
  },
  "effects": {
    "evt_002": {"writes": ["cart"], "idempotent": false}
  },
  "retries": {
    "evt_003": {"attempt": 2, "retry_of": "evt_002"}
  },
  "dependencies": [
    {
      "source_call_id": "evt_002",
      "target_call_id": "evt_004",
      "dependency_type": "data",
      "resource": "cart"
    }
  ]
}
```

Effects, retries, and explicit edges reference event IDs of recorded tool calls
in the same trace. `tool_effects` supplies defaults by tool name; call-specific
`effects` take precedence. See
[Dependency-aware comparison](dependency-aware.md) for effect semantics and
validation rules. Malformed dependency metadata is rejected explicitly.

## Integrity

`integrity.json` stores SHA-256 digests of the exact persisted bytes of:

- `manifest.json`
- `events.jsonl`
- `redactions.json`

`fork.json`, `evidence.json`, and `dependencies.json` are included when present,
so recorded provenance, evidence, and dependency metadata are covered by the same
record and editing them is reported as a mismatch. A known sidecar that is present but absent from the record is reported as
`integrity_unlisted_file`, so the file cannot be kept while its digest is
dropped. Deleting both the file and its digest leaves a bundle that verifies as
an ordinary recorded run; that limit is the reason this is described as evidence
about the bundle rather than proof of its origin.

It does not include itself. This detects accidental modification and ordinary
tampering when the expected integrity record is trusted. It is not a digital
signature.

## Compatibility

The schema version is currently `0.1`; the optional `fork.json`,
`evidence.json`, and `dependencies.json` did not change it. New readers should keep loading older valid
v0.1 bundles where possible. Readers that do not know `evidence.json` ignore the
unknown sidecar on load and do not verify its integrity; sidecar tamper evidence
exists only in versions that list it in `integrity.json`. Malformed evidence is
rejected clearly by readers that understand it. Missing integrity metadata means unverified
legacy, not verified. Older or hand-built events may also lack payload hashes;
they can still replay if their stored inputs exactly match the live calls, but
Stepfork reports computed fingerprints in diagnostics rather than silently
treating them as integrity-verified.
