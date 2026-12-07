# Good first issues and research tasks

These are proposed tasks, not opened GitHub issues. They are scoped so a new contributor can pick one up without adopting a large rewrite. Check the issue tracker first and claim work in a comment before starting. No contributor is assigned here.

## Good first issues

1. **Add one deterministic MCP fixture example** — improve the adoption pilot with a contract-focused fixture change; no MCP SDK needed. Acceptance: offline test, clear fixture, failure and fixed path.
2. **Audit a Stepfork-Bench task** — select one task and submit a reviewer report identifying ambiguous claims, valid alternatives, and invalid mutations. Do not modify expected results without maintainer discussion.
3. **Contribute a benchmark task** — author a new task using `research/stepfork_bench/challenge/` submission format. Requires a separate reviewer before inclusion in a reviewed track.
4. **Add a retrieval evidence regression test** — use local fixture documents and assert source/citation behavior with an offline test.
5. **Improve a CLI error reproduction** — add a minimal fixture and test for an unclear error path, preserving the existing trace format.
6. **Run a Python-version smoke test** — reproduce the documented quickstart on Python 3.11, 3.12, or 3.13 and report command, environment, and output.

## Independent research contributions

- Review a task without viewing strategy scores, and record author/reviewer overlap.
- Author a task and baseline implementation independently from its scorer.
- Produce a valid alternative trajectory for a task that currently has one fixture execution.
- Implement a DeepEval, Promptfoo, or Inspect AI adapter only after the shared oracle conformance test passes.
- Critique task similarity, mutation validity, category coverage, and result interpretation.

Research contributions must report what was actually run. Do not claim independent review if the same person authored or revised the task contract or oracle.
