# workflow.transient_read_idempotent_write.v1

**Category:** `multi_step_workflow`
**Specification version:** `1.0`
**Author:** project maintainer
**Reviewer:** none assigned; independent review pending

## Task specification

Retry a transient read once and perform one idempotent write after a successful read.

**Request:** Read service is available on retry; write request must occur exactly once.

## Deterministic baseline

The checked-in JSON fixture contains the fixed input, ordered tool requests and responses, final output, and (for RAG tasks) retrieval evidence. The runner constructs a Stepfork trace from that fixture; it does not call a model, network service, or MCP server.

Expected interactions:

1. `read_status` with `{"attempt": 1, "service": "billing"}` returns `{"error": "transient_unavailable"}`
2. `read_status` with `{"attempt": 2, "service": "billing"}` returns `{"healthy": true}`
3. `write_status` with `{"key": "run-77", "service": "billing", "value": "healthy"}` returns `{"created": true, "write_id": "W-77"}`

Expected final output:

```json
{
  "message": "Status recorded",
  "write_id": "W-77"
}
```

## Claims and controlled changes

The structured claims in the fixture enumerate required output, ordered tools, arguments, tool responses, and retrieval evidence where applicable. Three specification-violating mutations were declared before scoring:

- `workflow.transient_read_idempotent_write.v1.mut.arg` (`tool_argument_change`): Changes a required invocation argument explicitly fixed by this task contract; the operator does not infer validity from evaluator outcomes. Expected claim-pinned outcome: `claim_pinned_reject`.

- `workflow.transient_read_idempotent_write.v1.mut.response` (`tool_response_change`): Changes a required tool-result field whose value is stated in the task contract; the operator does not infer validity from evaluator outcomes. Expected claim-pinned outcome: `claim_pinned_reject`.

- `workflow.transient_read_idempotent_write.v1.mut.omit` (`missing_tool_call`): Removes a required interaction in the task contract, breaking the declared execution dependency. Expected claim-pinned outcome: `claim_pinned_reject`.

A benign alternative adds incidental `_debug_ref` metadata to the final output while preserving the task result. Strict run-pinned equality is expected to reject it; this is counted as a false positive for that strategy.

## Provenance and review

This task is maintainer-authored and has not been independently authored or reviewed. The mutation rationales and expected outcomes are predeclared in the machine-readable fixture but remain unadjudicated pending an independent reviewer.

Fixture: [`workflow.transient_read_idempotent_write.v1.json`](../tasks/workflow.transient_read_idempotent_write.v1.json)
