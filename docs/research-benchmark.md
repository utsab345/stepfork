# Research benchmark and real-world pilots

Stepfork-Bench currently contains 15 executable, maintainer-authored synthetic
tasks. They have not received independent review. The repository includes an
adversarial audit, task-authoring protocol, challenge submission format, and a
small external output-scorer conformance experiment. The conformance experiment
does not compare overall testing effectiveness.

## Review or contribute a task

Read the [task authoring protocol](https://github.com/utsab345/stepfork/blob/main/research/stepfork_bench/TASK_AUTHORING.md),
the [independent audit](https://github.com/utsab345/stepfork/blob/main/research/stepfork_bench/INDEPENDENT_AUDIT.md), and
the [challenge workflow](https://github.com/utsab345/stepfork/blob/main/research/stepfork_bench/challenge/README.md) before
submitting a task. Current tasks are maintainer-authored, and the public
evaluators mean they cannot be used for a blinded challenge round. Independent
review status and role overlap must be recorded accurately.

## Run the local integration pilots

The LangGraph, deterministic MCP-fixture, and local RAG pilots live in
[`examples/adoption_pilots/`](https://github.com/utsab345/stepfork/blob/main/examples/adoption_pilots/README.md). They use
offline data and require no paid API access:

```sh
uv run pytest tests/integration/test_langgraph_agent.py tests/integration/test_adoption_pilots.py -q
```

The examples demonstrate regression tests for refund eligibility, an incorrect
refund amount sent to an MCP-like local fixture, and a stale RAG citation.
They are examples, not production deployments or evidence of external
adoption.

## External scorer adapter experiment

The exact comparison task, configs, version pins, runner, raw output, and
interpretation are in
[`research/stepfork_bench/external_baselines/`](https://github.com/utsab345/stepfork/blob/main/research/stepfork_bench/external_baselines/README.md).
DeepEval, Promptfoo, and Inspect AI all ran the same output-only subset oracle
against three precomputed outputs. Do not interpret the result as a product
ranking, mutation-detection comparison, or independent validation.

The full research paper draft is
[`research/PAPER_DRAFT.md`](https://github.com/utsab345/stepfork/blob/main/research/PAPER_DRAFT.md). It retains the audit
findings and limitations; it is not peer reviewed.
