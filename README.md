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

## See Stepfork in Action

An agent has a bug. Stepfork records the execution, replays it,
shows what changed, and generates a regression test.

![Stepfork end-to-end terminal demo](assets/stepfork-demo.gif)

The demo shows:
- Recording buggy and corrected agent executions
- Inspecting and frozen-replaying recorded traces
- Comparing behavioral differences
- Exporting a pytest regression test
- Watching the test fail before the fix and pass afterward

Everything runs locally using deterministic fixtures. No API keys
or external services are required.


## Key Features

- **Record and replay:** Save completed or failed runs, inspect and validate
  traces, check bundle integrity, and replay instrumented tool and LLM calls
  with recorded responses.
- **Compare and evaluate:** Compare behavior-level trace differences, report
  coverage of observed instrumented calls, save named local baselines, and gate
  changes in CI. Deterministic evaluation specs assert output, tool use,
  trajectory, errors, and retrieval evidence. Coverage includes only observed
  instrumented calls.
- **Regression tests:** Export pytest tests with output and trajectory
  expectations, measure spec strength with controlled mutation testing,
  minimize failing traces, and fork a trace at a selected step.
- **Integrations:** Optional OpenAI Python SDK and LangGraph adapters for
  non-streaming calls, plus a framework-independent MCP client wrapper with
  deterministic fixtures. LangGraph can capture retrieval evidence and
  per-node context; see the [integration guide](docs/integrations.md).
- **Redaction:** Best-effort removal of common credential patterns while
  recording.

Evaluation specs and mutation campaigns run locally without an LLM judge or
database. See the [evaluation guide](docs/evaluation.md) and
[mutation testing guide](docs/mutation-testing.md).

Streaming model calls are not supported by the adapters. Calls outside
instrumented boundaries are not measured or intercepted.

## Research Extensions

Stepfork also includes experimental research workflows for investigating agent regression testing:

- **Incident-to-CI:** Demonstrates converting a synthetic agent incident into a sanitized trace and a reproducible pytest regression test. See the [incident-to-CI research workflow](research/incident_to_ci/README.md).
- **SQLite idempotency benchmark:** See the relevant benchmark documentation under `research/`.

These are research prototypes and should not be confused with production-ready incident management or database guarantees.

## Getting Started

### Requirements and installation

Stepfork supports Python 3.11, 3.12, and 3.13. Install it from PyPI:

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

Save this as `quickstart.py`. The offline example records a tool call and
captures the run output in `failure.sftrace`:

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

Run it from the directory containing `quickstart.py`, inspect and replay the
trace, then export a regression test for the expected behavior:

```bash
python -m pip install pytest
python quickstart.py
stepfork inspect failure.sftrace
stepfork replay failure.sftrace --entrypoint quickstart:run_agent --mode frozen
printf '{"notify": true}\n' > expected.json
stepfork export failure.sftrace \
  --entrypoint quickstart:run_agent \
  --expect-output expected.json \
  --output test_order_regression.py
```

Change the condition in `run_agent` to check for `"shipped"`, then run
`python -m pytest -q test_order_regression.py`. See the
[five-minute getting started guide](docs/getting-started.md),
[recording guide](docs/recording.md), and
[pytest export guide](docs/pytest-export.md) for the complete workflow.
See the [terminal demo](assets/stepfork-demo.gif).

## How It Works

**Instrument → record → frozen replay → compare → export a pytest regression**

Wrap the tool and LLM boundaries you want captured. Frozen replay strictly
matches those calls and substitutes recorded responses, so the wrapped bodies
are not run again.

<p align="center">
  <img src="assets/stepfork-workflow.png" alt="Stepfork workflow: instrument dependencies, record a run, replay, compare, and export a pytest regression" width="760" style="max-width: 100%; height: auto">
</p>

## Documentation

- [Documentation site](https://utsab345.github.io/stepfork/)
- [CLI reference](docs/cli.md)
- [Integrations](docs/integrations.md) · [LangGraph](docs/langgraph.md) · [OpenAI](docs/openai.md)
- [Behavioral baselines](docs/baselines.md) and the [runnable baseline example](docs/baseline-example.md)
- [RAG evidence](docs/rag.md)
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

The [CI workflow](.github/workflows/ci.yml) runs lint, formatting, MyPy,
pytest, and a package build on Python 3.11, 3.12, and 3.13. It also runs CLI
and trace smoke tests on macOS and Windows with Python 3.11 and 3.13. Separate
workflows replay recorded LangGraph regressions and gate an offline quickstart
against a named baseline.

The [baseline example](docs/baseline-example.md) shows the end-to-end workflow.
The [baseline regression workflow](.github/workflows/baseline-regression.yml)
loads a reviewed trace, records a deterministic candidate, and fails if its
behavior differs. Use the same commands above to reproduce CI failures locally.

## PyPI Releases

The package version is defined in
[`src/stepfork/version.py`](src/stepfork/version.py) and read dynamically by
the build configuration. Releases use Git tags in the `v<version>` form; the
tag must match the package version. Build and validate distributions locally:

```bash
uv build
uvx twine check dist/*
```

The [`Publish` workflow](.github/workflows/publish.yml) runs when a GitHub
Release is published. It builds the source distribution and wheel, validates
them, checks that the tag matches the package version, then publishes to PyPI
using trusted publishing (OIDC), without a stored API token. See the
[PyPI publishing checklist](docs/pypi-publishing.md) for release prerequisites
and steps.

## Security and Limitations

Stepfork is experimental. Redaction is not a guarantee against sensitive-data
leaks, integrity hashes are not signatures, and replay is not a sandbox. Review
traces before sharing them. Adapter streaming calls are not supported, and
coverage includes only observed instrumented calls. See the detailed
[security notes](docs/security.md).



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
