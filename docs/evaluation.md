# Deterministic evaluation

An evaluation spec declares task and behavior requirements independently of a
particular execution. Stepfork evaluates recorded traces or replay observations
and returns a machine-readable report. The core does not call an LLM judge.

Create a JSON spec:

```json
{
  "name": "refund-policy",
  "output": {
    "subset": {"approved": true},
    "required_paths": ["reason"]
  },
  "trajectory": {
    "called": ["lookup_order", "check_policy"],
    "not_called": ["issue_refund"],
    "sequence": ["lookup_order", "check_policy"]
  },
  "errors": {"should_fail": false}
}
```

Evaluate a bundle offline:

```bash
stepfork evaluate runs/refund.sftrace --spec tests/refund-evaluation.json
stepfork evaluate runs/refund.sftrace --spec tests/refund-evaluation.json --json
```

Checks can validate output equality, subsets, types and paths; tool selection,
counts, arguments and order; expected success or failure; tool outputs; and
retrieval evidence. Each check has a status and contributes to the weighted
score. A report distinguishes failed checks from evaluator errors. Use
`--fail-under` to set a score threshold, and `--output report.json` to save the
report.

Python callers can construct an `EvaluationSpec` and use
`evaluate_observation`, `evaluate_bundle`, or `evaluate_replay` from
`stepfork.evaluation`. Custom evaluators are registered by Python code; JSON
spec files cannot import or execute code. For mutation testing of a spec, see
[Mutation testing](mutation-testing.md).

For custom checks, `ObservedCall.output_digest` describes the output used by
the evaluation. Frozen replay of a fork uses the replacement result. A recorded
or live call that returns `None` has a digest for JSON `null`. A live call that
raises or reports no outcome has no output digest.

Evaluation is deterministic given the recorded observation, spec, and custom
evaluators. It checks what the trace captured; it cannot establish that
uninstrumented external behavior occurred.
