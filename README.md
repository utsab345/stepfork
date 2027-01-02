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

<p align="center">
  <img src="assets/stepfork-demo.gif" alt="Stepfork records an order-agent bug, replays and diffs traces, then runs the same pytest regression before and after the fix" width="100%" style="max-width: 100%; height: auto">
</p>

The demo records buggy and corrected agent executions, inspects the buggy
trace, replays its recorded tool result in frozen mode, compares the
behavioral difference, and exports a pytest regression that fails against
the bug and passes after the fix. It uses local fixtures and needs no API key.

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
- **Artifact verification:** Optional, independent post-execution verification
  of files produced by an agent (e.g. Anki exports). Semantic, byte-independent
  comparison with explicit materialization context. Under the P0 trusted-local
  scope this verifies final artifact content and declared producer execution;
  it does not provide general provenance, malicious-tool resistance, trace
  authenticity, or filesystem write causality. See the
  [artifact verification guide](docs/artifact-verification.md) and the
  [Anki example](examples/anki_artifact_verification/verify_anki.py).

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

Follow the [five-minute offline quickstart](docs/getting-started.md) for the
canonical installation, recording, frozen replay, diff, and pytest workflow.
It uses a deterministic order-status fixture and distinguishes the recorded
run from the separately supplied expected behavior. See
[Integrations](docs/integrations.md) for optional framework adapters.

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
- [Offline quickstart example](examples/quickstart/README.md) and
  [real-LLM case study](docs/real-llm-case-study.md)
- [CLI reference](docs/cli.md)
- [Integrations](docs/integrations.md) · [LangGraph](docs/langgraph.md) · [OpenAI](docs/openai.md)
- [Behavioral baselines](docs/baselines.md) and the [runnable baseline example](docs/baseline-example.md)
- [RAG evidence](docs/rag.md)
- [Artifact verification](docs/artifact-verification.md)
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

Stepfork is experimental. The P0 documentation is scoped to trusted-local
execution: a trusted runtime/trace/spec/workspace, trusted instrumented tools,
a controlled workspace, and no external workspace writers.

SUPPORTED:
Trusted-local execution under documented trusted runtime, trace, specification,
and controlled-workspace assumptions.

NOT GUARANTEED:
- Malicious-tool resistance.
- Untrusted trace authenticity.
- External-writer detection.
- Forged-evidence resistance.
- General filesystem write causality.

It does not claim general producer attribution, authenticated trace integrity,
or filesystem write causality. The release-gate residual findings are F1-F6:
F2, F3, and F5 are general-scope release blockers; F1, F4, and F6 are accepted
limitations for the trusted-local scope. Unkeyed integrity
metadata is tamper-evident against accidental changes but is not cryptographic
authentication and is not used as a runtime rejection. Redaction is not a
guarantee against sensitive-data leaks, and replay is not a sandbox. Review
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
