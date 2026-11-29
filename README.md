<p align="center">
  <img src="https://raw.githubusercontent.com/utsab345/stepfork/main/assets/stepfork-logo.png" alt="Stepfork logo" width="220" style="max-width: 100%; height: auto">
</p>

<h1 align="center">Stepfork</h1>

<p align="center">Record and replay AI agent behavior to catch regressions with reproducible tests.</p>

<p align="center">
  <a href="https://pypi.org/project/stepfork/"><img src="https://img.shields.io/pypi/v/stepfork" alt="PyPI version"></a>
  <a href="https://pypi.org/project/stepfork/"><img src="https://img.shields.io/pypi/pyversions/stepfork" alt="Python versions"></a>
  <a href="https://github.com/utsab345/stepfork/actions/workflows/ci.yml"><img src="https://github.com/utsab345/stepfork/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="https://github.com/utsab345/stepfork/blob/main/LICENSE"><img src="https://img.shields.io/github/license/utsab345/stepfork" alt="License"></a>
  <a href="https://utsab345.github.io/stepfork/"><img src="https://img.shields.io/badge/docs-MkDocs-blue" alt="Documentation"></a>
</p>

Stepfork is local-first behavioral regression testing for AI agents. Record
instrumented tool and LLM calls, replay their saved responses, compare runs,
and turn failures into pytest regression tests.

## What is Stepfork?

Agent tests that call live tools or models can be slow, costly, and
nondeterministic. Stepfork stores observed dependency calls in local `.sftrace`
bundles, then lets you replay and compare those runs without calling the
instrumented dependencies again.

## Key Features

- **Record and replay:** Save completed or failed runs, inspect and validate
  traces, check bundle integrity, and replay instrumented tool and LLM calls
  with recorded responses.
- **Compare and evaluate:** Compare behavior-level trace differences, report
  coverage of observed instrumented calls, save named local baselines, and gate
  changes in CI. Coverage does not include calls outside instrumented
  boundaries.
- **Regression tests:** Export pytest tests with output and trajectory
  expectations, minimize failing traces, and fork a trace at a selected step.
- **Integrations:** Optional OpenAI Python SDK and LangGraph adapters. The
  adapters support synchronous and asynchronous non-streaming calls. For
  current RAG recording limits and instrumentation considerations, see the
  [RAG replay reproducibility analysis](docs/rag-replay-reproducibility-gap-analysis.md).
- **Redaction:** Best-effort removal of common credential patterns while
  recording.

Adapter streaming calls are not supported. Coverage measures only observed
instrumented calls.

## Getting Started

### Requirements and installation

Stepfork requires Python 3.11–3.13. Install the package from PyPI:

```bash
pip install stepfork
```

Verify the installation and import path:

```bash
python -c "import stepfork; print('Stepfork installed successfully')"
```

The OpenAI and LangGraph adapters are optional extras:

```bash
pip install "stepfork[openai]"
pip install "stepfork[langgraph]"
```

### Quick example

Save this as `quickstart.py`. This offline example records a tool call and
captures the run's output in `failure.sftrace`:

```python
from stepfork import record, trace_tool


@trace_tool
def order_status(order_id: str) -> dict[str, str]:
    return {"order_id": order_id, "status": "shipped"}


def run_agent() -> dict[str, bool]:
    order = order_status("ORD-1001")
    return {"notify": order["status"] == "delivered"}  # Bug: should notify on shipment


if __name__ == "__main__":
    with record("order-agent", output="failure.sftrace") as session:
        result = run_agent()
        session.set_output(result)
    print(result)
```

Run it from the directory containing `quickstart.py`, inspect the trace, then
follow the complete guide to export and run a pytest regression:

```bash
python quickstart.py
stepfork inspect failure.sftrace
```

See the [complete getting started guide](docs/getting-started.md),
[recording guide](docs/recording.md), and [pytest export guide](docs/pytest-export.md).
The [terminal demo](scripts/terminal-demo/stepfork-demo.gif) shows the complete
workflow.

## How It Works

**Instrument → record → frozen replay → compare → export a pytest regression**

Wrap the tool and LLM boundaries you want captured. Frozen replay strictly
matches those calls and substitutes recorded responses, so the wrapped bodies
are not run again. Calls outside instrumented boundaries are not intercepted.

<p align="center">
  <img src="assets/stepfork-workflow.png" alt="Stepfork workflow: instrument dependencies, record a run, replay, compare, and export a pytest regression" width="760" style="max-width: 100%; height: auto">
</p>

## Documentation

- [Documentation site](https://utsab345.github.io/stepfork/)
- [CLI reference](docs/cli.md)
- [Integrations](docs/integrations.md) · [LangGraph](docs/langgraph.md) · [OpenAI](docs/openai.md)
- [Behavioral baselines](docs/baselines.md)
- [Security notes](docs/security.md)

## CI and Testing

Run the repository checks locally with `uv`:

```bash
uv sync --locked
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest --cov=stepfork --cov-report=term-missing
uv build
```

The [CI workflow](.github/workflows/ci.yml) runs lint, formatting, mypy, the
pytest suite, and a package build on Python 3.11, 3.12, and 3.13. It also runs
CLI and trace smoke tests on macOS and Windows with Python 3.11 and 3.13.
Additional workflows replay recorded LangGraph regressions and gate an offline
quickstart against a named baseline. The baseline example is documented in
[Behavioral baselines](docs/baselines.md) and implemented in
[`.github/workflows/baseline-regression.yml`](.github/workflows/baseline-regression.yml).

To reproduce a CI failure, use the same local checks above. For a specific
baseline failure, run:

```bash
uv run stepfork baseline save quickstart-order examples/quickstart/baseline.sftrace
uv run pytest -q tests/integration/test_baseline_workflow.py
uv run python -m examples.quickstart.record_candidate --output baseline-candidate.sftrace
uv run stepfork baseline compare quickstart-order baseline-candidate.sftrace
```

## PyPI Releases

The package name is `stepfork`; its version is managed in
[`src/stepfork/version.py`](src/stepfork/version.py) and read dynamically by
the build configuration. The release tag uses the `v<version>` form and must
match that file exactly. Build and validate distributions locally with the
same tools used in the publishing workflow:

```bash
uv build
uvx twine check dist/*
```

The [`Publish` workflow](.github/workflows/publish.yml) runs when a GitHub
Release is published. It builds the sdist and wheel, validates them, checks the
tag against the package version, then publishes using PyPI trusted publishing
(OIDC), without a stored API token. See the
[PyPI publishing checklist](docs/pypi-publishing.md) for release prerequisites
and steps. No release is created by these commands.

## Security and Limitations

Stepfork is experimental. Redaction is not a guarantee against sensitive-data
leaks, integrity hashes are not signatures, and replay is not a sandbox. Review
traces before sharing them. Adapters do not support streaming calls, and
coverage includes only observed instrumented calls. See the detailed
[security notes](docs/security.md).

## See It in Action

The [customer support refund case study](examples/customer_support_refund/README.md)
runs an offline workflow through recording, frozen replay, behavioral diff,
pytest export, fix verification, and trace minimization. It includes three
injected bugs and generated tests for buggy and fixed implementations.

```bash
uv run python examples/customer_support_refund/demo.py
uv run python examples/customer_support_refund/benchmark/harness.py
```

## How This Compares

Stepfork focuses on local record and replay of agent dependency boundaries,
behavioral diffs, and executable pytest regression tests generated from traces.
Related tools cover overlapping areas: [LangSmith](https://docs.langchain.com/langsmith/observability)
provides tracing, observability, datasets, and evaluation; [promptfoo](https://promptfoo.dev/docs/intro/)
is a CLI and library for evaluating and red-teaming LLM apps. Stepfork uses
recorded boundaries as replayable regression fixtures for code changes.

[Chronicle](https://arxiv.org/abs/2609.20625) studies cut-point replay, where
selected boundaries use recorded responses while others execute live; Stepfork
uses frozen replay with strict sequence matching. [AgentAssay](https://arxiv.org/abs/2603.02601)
studies stochastic regression testing, verdicts, coverage, mutation operators,
and behavioral fingerprints; Stepfork emphasizes deterministic replay and
local behavior assertions. See [OpenAI](docs/openai.md),
[LangGraph](docs/langgraph.md), and the general
[integration guide](docs/integrations.md) for adapter details. Offline CI
examples cover frozen replay and baseline comparison without provider
credentials; Stepfork does not currently provide a reusable GitHub Action or
an MCP adapter.

## Contributing

Contributions are welcome. Read the [contribution guide](CONTRIBUTING.md) and
[development instructions](docs/development.md), then open an issue or pull
request. Do not include credentials or unreviewed trace data in issues, tests,
or commits.

## Support Stepfork

If Stepfork is useful to you or your organization, consider supporting its
ongoing development through GitHub Sponsors using the Sponsor button on this
repository.

## License

Apache-2.0. See [LICENSE](LICENSE).
