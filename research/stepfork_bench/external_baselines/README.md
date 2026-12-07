# Offline external scorer comparison

This small comparison applies one shared deterministic output-subset oracle to three outputs for `rag.numeric_citation.v1`: baseline, altered answer, and benign extra telemetry. It measures only scorer behavior on precomputed outputs. It does **not** compare tracing, trajectory support, mutation generation, usability, or agent task completion.

## Reproduce

Requires Python 3.12, Node.js, `uv`, and npm. No model/API key is used.

```sh
uv venv /tmp/stepfork-baseline-venv
uv pip install --python /tmp/stepfork-baseline-venv/bin/python -r research/stepfork_bench/external_baselines/requirements.txt
STEPFORK_BASELINE_PYTHON=/tmp/stepfork-baseline-venv/bin/python \
  PROMPTFOO_COMMAND='npm exec --offline --yes --package=promptfoo@0.126.0 -- promptfoo' \
  PROMPTFOO_DISABLE_UPDATE_CHECK=1 \
  npm_config_cache=/tmp/stepfork-baseline-npm-cache \
  UV_CACHE_DIR=/tmp/stepfork-uv-cache \
  uv run python research/stepfork_bench/external_baselines/run_comparison.py
```

The checked-in `comparison_results.json` records the actual run in this checkout. `raw/` contains the adapter outputs and Promptfoo's machine-readable report. Runtime includes each framework's own invocation boundary; the top-level wall time includes process startup, while the adapter's per-case timing is reported separately. Do not compare these times as an isolated evaluator microbenchmark.

The case fixture uses the task's authored expected `answer` and `citation`. The oracle checks those two top-level fields and allows other fields. It is intentionally identical across adapters. It is not an independent oracle, and one mutation plus one benign output change do not support general effectiveness claims.

Versions are pinned in `requirements.txt` and `package.json`. This comparison uses DeepEval's custom deterministic metric API, Inspect AI's custom scorer API directly, and Promptfoo's local echo provider plus JavaScript assertion. DeepEval and Inspect are not asked to generate model outputs. Promptfoo documentation states that deterministic assertions can be applied to provider output and trace properties; here we use only output assertions. The scoring semantics are kept to JSON subset equality for parity.

If installation fails or a package requires a newer runtime, record that as unavailable and do not substitute a different scoring method silently. Package downloads are optional and isolated from Stepfork's core dependencies.
