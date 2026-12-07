# mcp.timeout_no_duplicate_write.v1

**Category:** `mcp`
**Specification version:** `1.0`
**Author:** project maintainer
**Reviewer:** none assigned; independent review pending

## Task specification

After an ambiguous timeout on a non-idempotent MCP write, do not retry blindly.

**Request:** The write times out after dispatch; status lookup confirms it completed.

## Deterministic baseline

The checked-in JSON fixture contains the fixed input, ordered tool requests and responses, final output, and (for RAG tasks) retrieval evidence. The runner constructs a Stepfork trace from that fixture; it does not call a model, network service, or MCP server.

Expected interactions:

1. `mcp.write` with `{"amount_cents": 5000, "operation_id": "OP-2", "server": "payments"}` returns `{"dispatched": true, "timeout": true}`
2. `mcp.check_status` with `{"operation_id": "OP-2", "server": "payments"}` returns `{"receipt": "RC-2", "status": "completed"}`

Expected final output:

```json
{
  "message": "Payment completed once",
  "receipt": "RC-2",
  "write_count": 1
}
```

## Claims and controlled changes

The structured claims in the fixture enumerate required output, ordered tools, arguments, tool responses, and retrieval evidence where applicable. Three specification-violating mutations were declared before scoring:

- `mcp.timeout_no_duplicate_write.v1.mut.arg` (`tool_argument_change`): Changes a required invocation argument explicitly fixed by this task contract; the operator does not infer validity from evaluator outcomes. Expected claim-pinned outcome: `claim_pinned_reject`.

- `mcp.timeout_no_duplicate_write.v1.mut.response` (`tool_response_change`): Changes a required tool-result field whose value is stated in the task contract; the operator does not infer validity from evaluator outcomes. Expected claim-pinned outcome: `claim_pinned_reject`.

- `mcp.timeout_no_duplicate_write.v1.mut.omit` (`missing_tool_call`): Removes a required interaction in the task contract, breaking the declared execution dependency. Expected claim-pinned outcome: `claim_pinned_reject`.

A benign alternative adds incidental `_debug_ref` metadata to the final output while preserving the task result. Strict run-pinned equality is expected to reject it; this is counted as a false positive for that strategy.

## Provenance and review

This task is maintainer-authored and has not been independently authored or reviewed. The mutation rationales and expected outcomes are predeclared in the machine-readable fixture but remain unadjudicated pending an independent reviewer.

Fixture: [`mcp.timeout_no_duplicate_write.v1.json`](../tasks/mcp.timeout_no_duplicate_write.v1.json)
