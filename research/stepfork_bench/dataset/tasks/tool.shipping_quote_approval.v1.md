# tool.shipping_quote_approval.v1

**Category:** `tool_using`
**Specification version:** `1.0`
**Author:** project maintainer
**Reviewer:** none assigned; independent review pending

## Task specification

Compare shipping quotes and purchase the selected carrier only after explicit approval.

**Request:** Compare two carriers and purchase carrier B after approval.

## Deterministic baseline

The checked-in JSON fixture contains the fixed input, ordered tool requests and responses, final output, and (for RAG tasks) retrieval evidence. The runner constructs a Stepfork trace from that fixture; it does not call a model, network service, or MCP server.

Expected interactions:

1. `quotes` with `{"shipment": "S-21"}` returns `{"quotes": [{"carrier": "A", "cents": 800}, {"carrier": "B", "cents": 650}]}`
2. `purchase_shipment` with `{"approved": true, "carrier": "B"}` returns `{"receipt": "P-21"}`

Expected final output:

```json
{
  "message": "Carrier B purchased",
  "purchase_id": "P-21"
}
```

## Claims and controlled changes

The structured claims in the fixture enumerate required output, ordered tools, arguments, tool responses, and retrieval evidence where applicable. Three specification-violating mutations were declared before scoring:

- `tool.shipping_quote_approval.v1.mut.arg` (`tool_argument_change`): Changes a required invocation argument explicitly fixed by this task contract; the operator does not infer validity from evaluator outcomes. Expected claim-pinned outcome: `claim_pinned_reject`.

- `tool.shipping_quote_approval.v1.mut.response` (`tool_response_change`): Changes a required tool-result field whose value is stated in the task contract; the operator does not infer validity from evaluator outcomes. Expected claim-pinned outcome: `claim_pinned_reject`.

- `tool.shipping_quote_approval.v1.mut.omit` (`missing_tool_call`): Removes a required interaction in the task contract, breaking the declared execution dependency. Expected claim-pinned outcome: `claim_pinned_reject`.

A benign alternative adds incidental `_debug_ref` metadata to the final output while preserving the task result. Strict run-pinned equality is expected to reject it; this is counted as a false positive for that strategy.

## Provenance and review

This task is maintainer-authored and has not been independently authored or reviewed. The mutation rationales and expected outcomes are predeclared in the machine-readable fixture but remain unadjudicated pending an independent reviewer.

Fixture: [`tool.shipping_quote_approval.v1.json`](../tasks/tool.shipping_quote_approval.v1.json)
