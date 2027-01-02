# SDK author-run evidence inventory

All entries below are existing **author-run** evidence, not independent reviewer results. Read only after the pre-execution oracle and predictions have been saved.

- `research/publication_feasibility/preflight/single_case_report.md` — source and execution report; author status CONDITIONAL PASS.
- `research/publication_feasibility/preflight/evidence_index.md` — artifact index and per-artifact hashes.
- `research/publication_feasibility/preflight/commands/` — capture, fixed replay, and buggy replay command JSON.
- `research/publication_feasibility/experiments/` — candidate validation and supporting harness scripts.
- `research/publication_feasibility/preflight/environment/` — Python 3.11.18 isolated environment inputs.
- `research/publication_feasibility/preflight/evidence/` — run records, trace-capture and replay evidence.
- `research/publication_feasibility/preflight/source_repositories/openai-agents-python.git` — locally preserved upstream repository.
- `legacy_reviewer_guide.md` and `legacy_reviewer_form.md` — preserved prior reviewer materials, copied without content changes.

The separate reviewer-side aggregate is `author_evidence_SHA256SUMS` in this directory. It covers the listed author evidence and support files; run `sha256sum -c` from the repository root as directed in `replication_instructions.md`. It supplements, but does not alter, the original per-artifact hashes. The existing evidence index explicitly leaves human review pending.
