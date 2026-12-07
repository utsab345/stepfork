# Mutation testing

Mutation testing checks whether an evaluation specification rejects controlled
changes to a recorded run. It helps distinguish assertions that describe an
intended behavior from assertions that only happen to pass for one trace.

Start with a trace that passes a deterministic evaluation spec, then run:

```bash
stepfork mutate runs/refund.sftrace --spec tests/refund-evaluation.json
```

The report lists detected (killed), surviving, and invalid mutations. Its score
is `killed / (killed + survived)`; invalid mutations are excluded. The command
returns 1 when a valid mutation survives and 2 when the input or baseline is
invalid. Use `--kind` to select one or more mutation kinds, `--max` to cap the
campaign, `--json` for machine-readable stdout, and `--output report.json` to
save a report.

Available mutations change tool arguments, remove tool calls, alter tool
responses, reorder adjacent tool calls, change final output values, or remove
retrieval evidence. The campaign mutates recorded observations; it does not
execute the agent or prove production behavior is correct. A surviving
mutation can indicate a missing assertion, but it can also reflect a change
that the written specification intentionally permits. Review the mutation and
the spec before tightening a contract.

Campaigns are deterministic for a fixed trace, evidence sidecar, spec, and
mutation limit. Reports contain mutation descriptions and evaluation details;
the campaign makes no network calls.
