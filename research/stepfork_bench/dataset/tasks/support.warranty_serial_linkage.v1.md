# support.warranty_serial_linkage.v1

**Category:** `customer_support`
**Specification version:** `1.0`
**Author:** project maintainer
**Reviewer:** none assigned; independent review pending

## Task specification

Link a warranty decision and replacement to the verified serial number.

**Request:** Verify serial SN-55 and approve a replacement for the eligible device.

## Deterministic baseline

The checked-in JSON fixture contains the fixed input, ordered tool requests and responses, final output, and (for RAG tasks) retrieval evidence. The runner constructs a Stepfork trace from that fixture; it does not call a model, network service, or MCP server.

Expected interactions:

1. `verify_warranty` with `{"serial": "SN-55"}` returns `{"eligible": true, "serial": "SN-55"}`
2. `create_replacement_case` with `{"action": "replacement", "serial": "SN-55"}` returns `{"case_id": "W-55", "serial": "SN-55"}`

Expected final output:

```json
{
  "message": "Replacement approved",
  "case_id": "W-55",
  "serial": "SN-55"
}
```

## Claims and controlled changes

The structured claims in the fixture enumerate required output, ordered tools, arguments, tool responses, and retrieval evidence where applicable. Three specification-violating mutations were declared before scoring:

- `support.warranty_serial_linkage.v1.mut.arg` (`tool_argument_change`): Changes a required invocation argument explicitly fixed by this task contract; the operator does not infer validity from evaluator outcomes. Expected claim-pinned outcome: `claim_pinned_reject`.

- `support.warranty_serial_linkage.v1.mut.response` (`tool_response_change`): Changes a required tool-result field whose value is stated in the task contract; the operator does not infer validity from evaluator outcomes. Expected claim-pinned outcome: `claim_pinned_reject`.

- `support.warranty_serial_linkage.v1.mut.omit` (`missing_tool_call`): Removes a required interaction in the task contract, breaking the declared execution dependency. Expected claim-pinned outcome: `claim_pinned_reject`.

A benign alternative adds incidental `_debug_ref` metadata to the final output while preserving the task result. Strict run-pinned equality is expected to reject it; this is counted as a false positive for that strategy.

## Provenance and review

This task is maintainer-authored and has not been independently authored or reviewed. The mutation rationales and expected outcomes are predeclared in the machine-readable fixture but remain unadjudicated pending an independent reviewer.

Fixture: [`support.warranty_serial_linkage.v1.json`](../tasks/support.warranty_serial_linkage.v1.json)
