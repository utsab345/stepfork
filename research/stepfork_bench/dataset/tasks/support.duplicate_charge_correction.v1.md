# support.duplicate_charge_correction.v1

**Category:** `customer_support`
**Specification version:** `1.0`
**Author:** project maintainer
**Reviewer:** none assigned; independent review pending

## Task specification

Correct one duplicate charge without refunding the legitimate charge twice.

**Request:** Customer has one settled charge and one duplicate charge of $24.

## Deterministic baseline

The checked-in JSON fixture contains the fixed input, ordered tool requests and responses, final output, and (for RAG tasks) retrieval evidence. The runner constructs a Stepfork trace from that fixture; it does not call a model, network service, or MCP server.

Expected interactions:

1. `get_charges` with `{"account": "A-4"}` returns `{"charges": [{"cents": 2400, "duplicate": false, "id": "C1"}, {"cents": 2400, "duplicate": true, "id": "C2"}]}`
2. `issue_duplicate_refund` with `{"charge_id": "C2"}` returns `{"cents": 2400, "refund_id": "RF2"}`

Expected final output:

```json
{
  "message": "Duplicate charge corrected",
  "refund_id": "RF2"
}
```

## Claims and controlled changes

The structured claims in the fixture enumerate required output, ordered tools, arguments, tool responses, and retrieval evidence where applicable. Three specification-violating mutations were declared before scoring:

- `support.duplicate_charge_correction.v1.mut.arg` (`tool_argument_change`): Changes a required invocation argument explicitly fixed by this task contract; the operator does not infer validity from evaluator outcomes. Expected claim-pinned outcome: `claim_pinned_reject`.

- `support.duplicate_charge_correction.v1.mut.response` (`tool_response_change`): Changes a required tool-result field whose value is stated in the task contract; the operator does not infer validity from evaluator outcomes. Expected claim-pinned outcome: `claim_pinned_reject`.

- `support.duplicate_charge_correction.v1.mut.omit` (`missing_tool_call`): Removes a required interaction in the task contract, breaking the declared execution dependency. Expected claim-pinned outcome: `claim_pinned_reject`.

A benign alternative adds incidental `_debug_ref` metadata to the final output while preserving the task result. Strict run-pinned equality is expected to reject it; this is counted as a false positive for that strategy.

## Provenance and review

This task is maintainer-authored and has not been independently authored or reviewed. The mutation rationales and expected outcomes are predeclared in the machine-readable fixture but remain unadjudicated pending an independent reviewer.

Fixture: [`support.duplicate_charge_correction.v1.json`](../tasks/support.duplicate_charge_correction.v1.json)
