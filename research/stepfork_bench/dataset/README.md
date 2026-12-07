# Stepfork-Bench executable dataset v1

This is a deterministic, offline dataset of 15 task contracts and trace fixtures, three each in five categories. Every task is authored by the project maintainer; no independent author or reviewer is claimed. Review status is `pending_independent_review` on every task.

Run from the repository root:

```sh
uv sync --locked
uv run python research/stepfork_bench/run_dataset.py --output research/stepfork_bench/dataset/results.json
uv run pytest tests/integration/test_stepfork_bench_dataset.py
```

The runner uses Python 3.11–3.13, the locked repository dependencies, fixed JSON fixtures, local trace replay, and deterministic evaluator. It makes no network or model calls during execution. No GPU or paid API is needed. A CPU-only machine with enough disk space for the locked Python environment is sufficient; runtime depends on the machine. Raw cases preserve each task/mutation/strategy outcome. Timing values are descriptive and intentionally excluded from stable-result comparisons. `results.json` is generated output; rerunning the command replaces it.

Each task JSON has its own specification, baseline events, claims, three declared specification-violating mutations, a benign equivalent, author/reviewer metadata, and expected outcomes. Its sibling Markdown document summarizes the contract. Mutations are fixture-level controlled interventions, not independently implemented live agents. Results are exploratory and should not be treated as population estimates. All tasks are project-maintainer authored and await independent review.
