# Early Adopter Guide

Stepfork is early-stage: APIs, the CLI, and the `.sftrace` format may change.
Try it on a noncritical workflow, and treat results as a testing aid rather
than a claim of production readiness or broad adoption. Feedback is welcome.

## Who should try Stepfork?

- **LangGraph agents:** trace model and tool boundaries with the
  [LangGraph adapter](../langgraph.md).
- **Tool-calling LLM applications:** instrument tools and model requests using
  the [core workflow](../getting-started.md).
- **MCP-based agents:** wrap `list_tools` and `call_tool` with the
  [MCP adapter](../mcp.md).
- **RAG applications:** observe wrapped retrieval and assembled context using
  [RAG evidence capture](../rag.md).
- **Multi-step agent workflows:** replay instrumented calls and compare
  behavior across runs; see [integrations](../integrations.md).

## Three-step tester checklist

1. **Run the quickstart.** Follow the
   [installation and five-minute workflow](../getting-started.md) to understand
   recording, frozen replay, diff, and pytest export.
2. **Try one boundary in your project.** Wrap one tool with `@trace_tool` or
   one model request with `llm_request`; use an adapter if your framework has
   one. Only instrumented calls are recorded and frozen.
3. **Report what happened.** Open a
   [GitHub issue](https://github.com/utsab345/stepfork/issues) with the
   Stepfork/Python versions, exact commands, relevant behavioral diff, and a
   small reproducible example. Prefer synthetic data; review traces before
   sharing them.

Stepfork is available on [PyPI](https://pypi.org/project/stepfork/). The
quickstart documents the current release installation and supported Python
versions.

## Limits and safety

Frozen replay substitutes recorded responses only at instrumented boundaries;
unwrapped dependencies can still run normally. Replay is not a sandbox, and
your code runs with its usual privileges. Redaction is best-effort, and
integrity hashes are not signatures. Review traces for private data and
credentials before sharing. See [Security](../security.md) for details.
