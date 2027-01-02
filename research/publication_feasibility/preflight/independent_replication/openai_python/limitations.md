# OpenAI Python case limitations

- The issue describes version 2.35.0; the selected pair is 3.13.0. The author provenance audit reports byte-identical faulty accumulator source and a direct-child fix relationship; independent source verification is still required.
- Deterministic local `httpx2.MockTransport` responses only; no live API, credentials, or remote tool execution.
- The fixture covers duplicate physical `tool_calls` entries for the same logical index plus argument fragments. Interleaving distinct logical calls and broader stream patterns are not claimed or tested.
- The request is non-strict because an initial strict probe failed while parsing incomplete partial arguments before demonstrating the target aggregation behavior. This is disclosed in the author oracle and raw evidence.
- The tool boundary is frozen StepFork capture/replay; replay preserves stored outputs rather than re-running the SDK accumulator. Correctness is assessed on live mocked captures.
- Author run used Python 3.12.16, uv 0.14.0, OpenAI Python 3.13.0, StepFork 0.3.1, and a digest-pinned container. Reviewer-specific path adaptation and environment rebuild must be documented.
- Author status is CONDITIONAL PASS; no independent reviewer or independent run is recorded.
