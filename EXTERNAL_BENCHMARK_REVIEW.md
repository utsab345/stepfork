# External benchmark review guide

This release request provides an **offline, maintainer-authored review
artifact**. It is not an independent benchmark validation or evidence of
external adoption.

## Setup

Use Python 3.12 and the locked environment:

```sh
git clone https://github.com/utsab345/stepfork.git
cd stepfork
uv sync --locked
```

The benchmark and adoption pilots make no model or network calls.

## Reproduce the benchmark

```sh
uv run python research/stepfork_bench/run_dataset.py \
  --output /tmp/stepfork-bench-results.json
uv run pytest tests/integration/test_stepfork_bench_dataset.py \
  tests/unit/test_bench_challenge.py -q
```

Expected: 15 task IDs, 45 valid mutations, 180 task/mutation/strategy rows,
and 15 benign cases. The checked-in JSON is
`research/stepfork_bench/dataset/results.json`.

Do not report the 45/45 claim-pinned or run-pinned mutation results as
independently validated effectiveness. The internal audit explains the
circularity and fixture construction:
`research/stepfork_bench/INDEPENDENT_AUDIT.md`.

## Review scope

For one task, submit findings on:

- contract clarity and ambiguity;
- whether baseline behavior satisfies the contract;
- whether mutations actually violate named claims;
- whether benign alternatives remain behavior-preserving;
- overly restrictive trajectory requirements;
- hidden fixture/scorer dependencies.

Use `research/stepfork_bench/TASK_AUTHORING.md` and the task JSON/Markdown pair.
Do not change expected outcomes merely to make the runner pass.

## Blind challenge

Use `research/stepfork_bench/challenge/README.md` and
`challenge/submission_template.json`.

```sh
uv run python research/stepfork_bench/challenge/validate_submission.py \
  path/to/submission.json
```

Structural validation only. A blind round requires an external custodian,
frozen packets, role-separated adjudication, and private task-specific
evaluator mappings until submissions are sealed.

## External scorer conformance

The optional framework comparison uses local precomputed outputs. Install its
version-pinned Python and Node dependencies in isolated caches and run:

```sh
uv venv /tmp/stepfork-baseline-venv
uv pip install --python /tmp/stepfork-baseline-venv/bin/python \
  -r research/stepfork_bench/external_baselines/requirements.txt
STEPFORK_BASELINE_PYTHON=/tmp/stepfork-baseline-venv/bin/python \
  PROMPTFOO_COMMAND='npm exec --offline --yes --package=promptfoo@0.126.0 -- promptfoo' \
  PROMPTFOO_DISABLE_UPDATE_CHECK=1 \
  npm_config_cache=/tmp/stepfork-baseline-npm-cache \
  UV_CACHE_DIR=/tmp/stepfork-uv-cache \
  uv run python research/stepfork_bench/external_baselines/run_comparison.py
```

This compares one two-field output oracle across three frameworks. It does not
compare trajectory support, retrieval, mutation detection, agent execution,
usability, or broader effectiveness. The result is recorded in
`research/stepfork_bench/external_baselines/comparison_results.json`.

## Offline pilots

```sh
uv run pytest \
  tests/integration/test_langgraph_agent.py \
  tests/integration/test_adoption_pilots.py -q
```

These tests demonstrate local red/green regression examples for LangGraph,
MCP-like tool calls, and RAG citations. They are synthetic integration
examples, not production or external-adoption evidence.

## Feedback

Open a task-review issue or discussion and include:

- task ID and exact command;
- framework, Python/Node version, OS, and output;
- whether the finding is ambiguous, mutation-invalid, benign-but-rejected,
  or circular;
- author/reviewer role overlap.

Do not publish API keys, private prompts, credentials, or sensitive traces.
