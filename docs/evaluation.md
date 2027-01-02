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

## Match a query and its results in one retrieval

By default, retrieval checks apply across the run. If a travel lookup returns
the meal policy and a meal lookup returns the travel policy, the trace contains
both the travel query and the travel policy. Checking for each separately passes.

To require that the travel lookup itself returned the travel policy, use:

```python
from stepfork.evaluation import EvaluationSpec, RetrievalExpectation
from stepfork.trace import query_digest

spec = EvaluationSpec(
    name="travel lookup",
    retrieval=RetrievalExpectation(
        query_digest=query_digest("Travel cap"),
        required_document_ids=["travel"],
        require_same_record=True,
    ),
)
```

Setting `require_same_record` to `true` in a JSON spec works the same way.
It adds one scored check, `retrieval.same_record`, alongside the existing
checks. At least one record must satisfy all specified query and results
digests, required document IDs, required item digests and `min_items` together.
A later retry can qualify. Partial matches across retries cannot. `min_records`
still counts records across the run.

This establishes what was recorded together. Different items in that record
can satisfy different requirements. To pin a specific document version, use
its item digest. Whether the answer used that item or the item supports the
claim requires separate checks.
