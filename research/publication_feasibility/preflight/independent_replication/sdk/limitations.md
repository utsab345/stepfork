# SDK case limitations

- The instrumented boundary is `_MCPServerWithClientSession.call_tool()` directly, not a full Agent execution.
- The fake/counting MCP session is local; no remote MCP server, external tool, or live model is exercised.
- The fixed implementation rejects the malformed arguments before the instrumented session boundary. Consequently, the fixed trace contains no MCP tool event; the buggy reintroduction is the path expected to become unexpected during regression evaluation.
- The candidate version used for buggy reintroduction is the v0.8.2 release SHA. The PR-parent revision is a separate pre-fix comparison point; reviewers must independently explain why each is relevant.
- Original per-artifact hashes remain unchanged. The separate reviewer-side `author_evidence_SHA256SUMS` supplies an aggregate snapshot over the evidence, commands, environment, source repository files, test fixture, and supporting scripts.
- Python 3.11.18 and exact dependency pins are documented in the preserved guide/environment, but reviewers must record their own rebuilt image and manifest.
- Author status is CONDITIONAL PASS; no independent execution or reviewer is recorded.
