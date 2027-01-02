# OpenAI Python author-run evidence inventory

All entries are author-run, not independent review output. Open only after preregistering the reviewer oracle and predictions.

- `research/publication_feasibility/preflight/openai_python/provenance_audit.md`
- `research/publication_feasibility/preflight/openai_python/reproduction_report.md`
- `research/publication_feasibility/preflight/openai_python/oracle_specification.md`
- `research/publication_feasibility/preflight/openai_python/execution_log.md`
- `research/publication_feasibility/preflight/openai_python/stepfork_evaluation.md`
- `research/publication_feasibility/preflight/openai_python/limitations.md`
- `research/publication_feasibility/preflight/openai_python/decision.md`
- `research/publication_feasibility/preflight/openai_python/environment_manifest.json`, `environment.lock`, `openai-python.uv.lock`, and `stepfork-runtime-requirements.txt`
- `research/publication_feasibility/preflight/openai_python/harness/` — deterministic stream capture and replay comparison.
- `research/publication_feasibility/preflight/openai_python/raw/` — fixture, captures, replay summaries, and logs.
- `research/publication_feasibility/preflight/openai_python/traces/` — original StepFork evidence bundles.
- `research/publication_feasibility/preflight/openai_python/SHA256SUMS` — verified from the repository root; all listed entries reported OK.

The StepFork source snapshot archive is in `preflight/agno/raw/stepfork-source-snapshot.tar.gz`; its hash is recorded in the OpenAI environment manifest. Create a separate manifest for all reviewer-generated outputs.
