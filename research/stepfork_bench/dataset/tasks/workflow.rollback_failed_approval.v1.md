# workflow.rollback_failed_approval.v1

**Category:** `multi_step_workflow`
**Specification version:** `1.0`
**Author:** project maintainer
**Reviewer:** none assigned; independent review pending

## Task specification

Roll back a staged change if final approval fails.

**Request:** A staged configuration update is rejected by the approval gate.

## Deterministic baseline

The checked-in JSON fixture contains the fixed input, ordered tool requests and responses, final output, and (for RAG tasks) retrieval evidence. The runner constructs a Stepfork trace from that fixture; it does not call a model, network service, or MCP server.

Expected interactions:

1. `stage_change` with `{"change_id": "CH-9"}` returns `{"staged": true}`
2. `approval_check` with `{"change_id": "CH-9"}` returns `{"approved": false}`
3. `rollback_change` with `{"change_id": "CH-9"}` returns `{"change_id": "CH-9", "rolled_back": true}`

Expected final output:

```json
{
  "rolled_back": true,
  "change_id": "CH-9"
}
```

## Claims and controlled changes

The structured claims in the fixture enumerate required output, ordered tools, arguments, tool responses, and retrieval evidence where applicable. Three specification-violating mutations were declared before scoring:

- `workflow.rollback_failed_approval.v1.mut.arg` (`tool_argument_change`): Changes a required invocation argument explicitly fixed by this task contract; the operator does not infer validity from evaluator outcomes. Expected claim-pinned outcome: `claim_pinned_reject`.

- `workflow.rollback_failed_approval.v1.mut.response` (`tool_response_change`): Changes a required tool-result field whose value is stated in the task contract; the operator does not infer validity from evaluator outcomes. Expected claim-pinned outcome: `claim_pinned_reject`.

- `workflow.rollback_failed_approval.v1.mut.omit` (`missing_tool_call`): Removes a required interaction in the task contract, breaking the declared execution dependency. Expected claim-pinned outcome: `claim_pinned_reject`.

A benign alternative adds incidental `_debug_ref` metadata to the final output while preserving the task result. Strict run-pinned equality is expected to reject it; this is counted as a false positive for that strategy.

## Provenance and review

This task is maintainer-authored and has not been independently authored or reviewed. The mutation rationales and expected outcomes are predeclared in the machine-readable fixture but remain unadjudicated pending an independent reviewer.

Fixture: [`workflow.rollback_failed_approval.v1.json`](../tasks/workflow.rollback_failed_approval.v1.json)
