# Contributing to Stepfork

Thanks for helping build Stepfork.

Stepfork targets Python 3.11, 3.12, and 3.13 and uses `uv` for dependency and
environment management.

## Local Setup

```bash
git clone https://github.com/utsab345/stepfork.git
cd stepfork
uv sync
```

This creates a venv with runtime and development dependencies, including
ruff, mypy, pytest, and MkDocs.

## Day-to-Day Workflow

Start a feature branch:

```bash
git checkout -b my-feature
```

Make your change, then run every check before committing:

```bash
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv build
uv run mkdocs build --strict
```

- `uv run ruff format .` will fix formatting in place.
- `uv build` builds the sdist and wheel; verify the artifact names and that
  the package imports from a fresh venv of the wheel.

## Demo and Regression Tests

Run the runnable demos to confirm they still work end to end:

```bash
uv run python examples/quickstart/demo.py
uv run python examples/booking_agent/demo.py
uv run python examples/refund_agent/demo.py
```

Each demo records a buggy run, freeze-replays it, diffs it against the
corrected run, and exports a pytest regression test that fails on the buggy
entrypoint and passes on the fixed one. Add integration tests alongside new
behaviors; existing integration tests live in `tests/integration/`.

## Pull Requests

Keep pull requests focused and conventional. Commit messages use a single-line
Conventional Commits subject:

```text
feat: add --dry-run to replay
fix: report divergence path in replay mismatch
docs: document the trace format
test: add integration test for redaction
chore: bump dev toolchain
```

Confine each PR to one logical change. Include tests for behavioral changes,
and update documentation when user-facing behavior changes. No force-push, no
empty commits.

Do not include credentials, API keys, tokens, private data, or sensitive trace
data in issues, tests, examples, fixtures, or commits.

## Documentation and Docs Site

The documentation site builds from `docs/` with MkDocs:

```bash
uv run mkdocs serve   # local preview
uv run mkdocs build --strict   # CI runs this; strict mode catches broken links
```

New pages go in `docs/` and are added to the `nav` block in `mkdocs.yml`.
Pages with code output should use output verified by actually running the
documented commands.

## Current Scope

The released v0.3.0 workflow is:

```text
trace → inspect → replay → diff → pytest
```

The working tree also develops deterministic evaluation, MCP fixtures, and
mutation testing. Check `IMPLEMENTATION_PLAN.md` for their status and the next
milestones; do not describe unreleased code as available in a published
version. Hosted services are out of scope. Framework adapters should remain
optional and be backed by integration-specific tests.

## Good First Contributions

- Add offline fixtures and focused failure-path tests for evaluation checks.
- Improve CLI help and error messages without changing exit-code contracts.
- Add examples showing assertions for an agent behavior not yet covered.
- Review docs for claims that exceed current, tested behavior.

Before opening an issue for a larger feature, describe the user problem,
compatibility impact, deterministic test plan, and maintenance cost. No funding,
sponsorship, organizational adoption, or external contributor commitments are
currently implied. Organizations interested in sustaining the project can
open a discussion about a scoped sponsorship for maintenance, compatibility
testing, or documentation; any arrangement should be public and reported
accurately.

The current proposed issue list is in [GOOD_FIRST_ISSUES.md](GOOD_FIRST_ISSUES.md).
These are suggestions, not issues already opened or assigned.

## Benchmark task contributions and review

Start with the [task authoring protocol](research/stepfork_bench/TASK_AUTHORING.md)
and [challenge submission guide](research/stepfork_bench/challenge/README.md).
The challenge validator checks JSON structure only; task validity and expected
behavior need separate human review. Do not edit the expected outcomes of an
existing benchmark task to make an evaluator pass. Submit a new task or a
review note and preserve author/reviewer roles in its metadata.

The current 15 tasks and the small external scorer experiment are maintainer
authored and not independently reviewed. The report in
`research/stepfork_bench/INDEPENDENT_AUDIT.md` documents known validity issues.
The public scorer means the existing dataset cannot support a blind mutation
round. A future blind round requires a separate custodian and a new task whose
task-specific scorer stays private until submissions and labels are frozen.

## Reproduce the offline adoption pilots

The LangGraph, MCP fixture, and RAG examples are documented in
[`examples/adoption_pilots/README.md`](examples/adoption_pilots/README.md).
They use deterministic local fixtures and do not require paid model access.
Please report the exact command, Python version, operating system, and whether
the buggy and fixed regression cases behaved as documented. Do not upload
private traces or credentials. Discussion templates for questions and task
reviews live under `.github/DISCUSSION_TEMPLATE/`; they are prompts, not
evidence that a discussion or external review has occurred.

Contributor credit is opt-in and described in
[`CONTRIBUTOR_RECOGNITION.md`](CONTRIBUTOR_RECOGNITION.md). A proposed
onboarding campaign is in [`DEVELOPER_ONBOARDING_CAMPAIGN.md`](DEVELOPER_ONBOARDING_CAMPAIGN.md);
it has not been sent or run.
