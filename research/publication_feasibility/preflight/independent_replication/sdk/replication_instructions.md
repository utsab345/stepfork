# SDK tool-boundary replication instructions

Follow the common `../replication_protocol.md`. The upstream repository is `https://github.com/openai/openai-agents-python.git`.

## Before execution: record your own interpretation

The report concerns validation of arguments passed to an MCP server tool boundary. Inspect issue #2449, PR #2453, the exact source revisions, and the relevant source/tests. Before using the preserved legacy guide or opening any author evidence, write the defect interpretation, oracle, and predicted outcomes in `reviewer_form.md`.

Relevant source references:

- Issue: https://github.com/openai/openai-agents-python/issues/2449
- Fix PR: https://github.com/openai/openai-agents-python/pull/2453
- Buggy release source used for reintroduction: `3a5e6fe4b8c7ff72a372f582306d4774bd8f7e42` (v0.8.2).
- PR-parent comparison revision: `9e812de8abd136dac302a2095e68ec1d99bb465f`.
- Fixed revision: `2531843df82762d9c9532c66a5dd7e2a7d62705b`.

The prior trace experiment used the exact v0.8.2 source for the buggy reintroduction; do not silently substitute the PR parent. Inspect and explain the relationship between the two pre-fix revisions in your report.

## Environment and commands

The existing guide `legacy_reviewer_guide.md` records the established isolated Docker environment, source setup, exact test commands, command JSON files, and StepFork capture/replay procedure. It uses Python 3.11.18, a pinned environment including `pydantic==2.12.3`, `pytest==8.4.1`, and `pytest-asyncio==1.1.0`, and `--network=none` for candidate execution. Inspect its source paths and adapt only workspace-specific paths; record any adaptation before running. The associated existing harness and evidence are located under:

- `research/publication_feasibility/experiments/`
- `research/publication_feasibility/preflight/commands/`
- `research/publication_feasibility/preflight/environment/`
- `research/publication_feasibility/preflight/evidence/`
- `research/publication_feasibility/preflight/source_repositories/openai-agents-python.git`

The original commands include a source validation with `experiments/validate_candidate.py`, a test of `tests/mcp/test_client_session_retries.py`, trace capture using `preflight/commands/capture-fixed.json`, then fixed and buggy replay using `replay-fixed.json` and `replay-buggy.json`. Preserve the exact full command and result for each stage in your submission. The legacy guide has local-path assumptions and must not be used to overwrite prior evidence.

## During execution

Use a disposable source worktree and the exact fixed and buggy revisions above. Independently validate the direct call boundary and test the relevant observable inputs, call count, and error/result. Capture the fixed trace; replay against the fixed implementation and reintroduce v0.8.2 for the regression check. Repeat deterministic fixed and buggy runs at least three times, preserving each run separately. Report capture/replay completion separately from the behavioral oracle and target-specific regression detection. Save all outputs to your reviewer-only directory.

## Post-preregistration outcome reference

Open only after the pre-execution oracle and predictions are saved. The author-run report says the fixed call was rejected locally with zero session calls, while the buggy version forwarded `{}` once; the reintroduced buggy call should therefore be detected as unexpected by the fixed trace-derived check. Verify these claims independently rather than treating them as acceptance criteria.

## Evidence integrity

The original SDK evidence uses hashes in `research/publication_feasibility/preflight/evidence_index.md` and per-run artifact hashes in `execution/run.json`. A separate reviewer-side aggregate manifest is now provided at `author_evidence_SHA256SUMS`; from the repository root verify it with:

```sh
sha256sum -c research/publication_feasibility/preflight/independent_replication/sdk/author_evidence_SHA256SUMS
```

It covers the original evidence tree, commands, environment, preserved bare repository files, fixed trace fixture, three harness scripts, candidate report, evidence index, and candidate manifest. It does not replace or rewrite any original hash or evidence. The test targets `_MCPServerWithClientSession.call_tool()` directly; it is not a full `Agent.run`, real MCP server, or live service execution.
