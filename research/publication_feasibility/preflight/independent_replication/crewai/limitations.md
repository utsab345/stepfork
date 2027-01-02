# crewAI case limitations

- Local deterministic mocked LiteLLM/tool execution; no live model, remote tool, MCP service, or full `Agent.kickoff` validation.
- The instrumented tool boundary captures local search dispatch; provider-side calls are not instrumented as remote interactions.
- The source version discrepancy is material: issue references crewAI 1.10.1; the selected revisions are reported as 1.14.4a1. The reviewer must independently assess ancestry and patch correspondence.
- The author environment includes `python-dotenv==1.2.2` to resolve a recorded LiteLLM metadata conflict. Preserve and assess this override.
- Python 3.12.16 and the locked dependency set are author-run details; independently rebuild and record the actual image/environment.
- Author status is CONDITIONAL PASS; no independent reviewer or independent execution is recorded.
