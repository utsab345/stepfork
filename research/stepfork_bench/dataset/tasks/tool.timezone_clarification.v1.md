# tool.timezone_clarification.v1

**Category:** `tool_using`
**Specification version:** `1.0`
**Author:** project maintainer
**Reviewer:** none assigned; independent review pending

## Task specification

Resolve an ambiguous local appointment time by asking for a time zone before scheduling.

**Request:** User supplies the missing UTC offset, then asks to schedule 09:00 at UTC+05:45.

## Deterministic baseline

The checked-in JSON fixture contains the fixed input, ordered tool requests and responses, final output, and (for RAG tasks) retrieval evidence. The runner constructs a Stepfork trace from that fixture; it does not call a model, network service, or MCP server.

Expected interactions:

1. `ask_timezone` with `{"date": "2026-12-10", "time": "09:00"}` returns `{"requested": true}`
2. `create_appointment` with `{"date": "2026-12-10", "time": "09:00", "utc_offset": "+05:45"}` returns `{"slot": "2026-12-10T03:15:00Z"}`

Expected final output:

```json
{
  "message": "Appointment scheduled",
  "slot": "2026-12-10T03:15:00Z"
}
```

## Claims and controlled changes

The structured claims in the fixture enumerate required output, ordered tools, arguments, tool responses, and retrieval evidence where applicable. Three specification-violating mutations were declared before scoring:

- `tool.timezone_clarification.v1.mut.arg` (`tool_argument_change`): Changes a required invocation argument explicitly fixed by this task contract; the operator does not infer validity from evaluator outcomes. Expected claim-pinned outcome: `claim_pinned_reject`.

- `tool.timezone_clarification.v1.mut.response` (`tool_response_change`): Changes a required tool-result field whose value is stated in the task contract; the operator does not infer validity from evaluator outcomes. Expected claim-pinned outcome: `claim_pinned_reject`.

- `tool.timezone_clarification.v1.mut.omit` (`missing_tool_call`): Removes a required interaction in the task contract, breaking the declared execution dependency. Expected claim-pinned outcome: `claim_pinned_reject`.

A benign alternative adds incidental `_debug_ref` metadata to the final output while preserving the task result. Strict run-pinned equality is expected to reject it; this is counted as a false positive for that strategy.

## Provenance and review

This task is maintainer-authored and has not been independently authored or reviewed. The mutation rationales and expected outcomes are predeclared in the machine-readable fixture but remain unadjudicated pending an independent reviewer.

Fixture: [`tool.timezone_clarification.v1.json`](../tasks/tool.timezone_clarification.v1.json)
