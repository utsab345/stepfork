# SDK independent replication handoff

## Research question

This case examines required-argument validation at the OpenAI Agents SDK's MCP tool-call boundary: how does the selected implementation handle an invocation that omits a required field, and what is observable at the MCP session boundary? The preflight is a deterministic SDK/tool-boundary study, not a full model-driven Agent run or a remote MCP service test.

The reviewer must derive and record the behavioral contract and oracle independently from the upstream issue, patch, source, and maintainer tests before consulting any author-run outcome.

## Exact source

- Repository: `https://github.com/openai/openai-agents-python`
- Issue: `https://github.com/openai/openai-agents-python/issues/2449`
- Fix PR: `https://github.com/openai/openai-agents-python/pull/2453`
- Buggy release used for the reported-defect reproduction and reintroduction: **v0.8.2**, full commit `3a5e6fe4b8c7ff72a372f582306d4774bd8f7e42`.
- Fixed merge commit: **v0.8.3**, full commit `2531843df82762d9c9532c66a5dd7e2a7d62705b`.
- PR-parent comparison revision: `9e812de8abd136dac302a2095e68ec1d99bb465f`. It is a distinct pre-fix revision; do not substitute it for the issue-reported v0.8.2 release in the reproduction/reintroduction commands.
- PR head: `6f31d49fb62111c371271decac8897f870f8d0f9`.

The reviewer must verify the repository, exact commit identities, tag, parent relationship, package metadata, patch, and relevant source/test paths. Record full SHAs and the verification commands. Do not use the stale candidate-manifest commit fields as source-of-truth.

## Staged disclosure

**Stage 1 — before viewing author outcomes:** provide this handoff, the common protocol and independence requirements, the case reviewer form, exact source and environment inputs, and command/harness files. Use a clean disposable execution workspace whose `preflight_fixtures/OAAG-MCP-REQUIRED-003/` directory has no author trace. The reviewer should inspect the upstream issue/source and record a timestamped defect interpretation, oracle criteria, and predicted observations in a new reviewer submission.

**Withhold through the reviewer’s own execution:** `replication_instructions.md` (it contains a post-preregistration outcome reference), `legacy_reviewer_guide.md`, `legacy_reviewer_form.md`, `evidence_inventory.md`, `single_case_report.md`, `evidence_index.md`, original evidence outputs, original traces, the author trace fixture, and `author_evidence_SHA256SUMS`. The legacy guide and reports contain author interpretations and outcomes. Do not put the author's trace at the fixture path in the reviewer's execution workspace.

**Stage 2 — after the reviewer has saved their own execution results:** provide a separate, complete, read-only snapshot of the author bundle, including the author trace, reports, raw outputs, and `author_evidence_SHA256SUMS`. Do not merge this snapshot into the reviewer’s execution workspace. Verify the snapshot manifest before manually opening any author outcome file; then compare the evidence without replacing reviewer records.

## Reviewer package inventory

Files in this `sdk/` directory:

- `README.md` — case overview and staged-disclosure notice.
- `replication_instructions.md` — case-specific source and execution summary; withhold through the reviewer’s own execution because it includes an author outcome reference.
- `reviewer_handoff.md` — this transfer and execution guide.
- `reviewer_form.md` — new independent reviewer record; complete the pre-execution sections first.
- `limitations.md` — scope and known instrumentation limitations.
- `evidence_inventory.md` — author evidence index; withhold until the reviewer has recorded their own execution results.
- `legacy_reviewer_guide.md` and `legacy_reviewer_form.md` — preserved prior SDK-specific materials; withhold because the guide reports author outcomes.
- `author_evidence_SHA256SUMS` — reviewer-side aggregate snapshot manifest for the original evidence/support files; deliver with the Stage 2 author snapshot.

Shared process files one level above this directory:

- `../README.md`
- `../replication_protocol.md`
- `../reviewer_form.md`
- `../independence_requirements.md`
- `../decision_policy.md`
- `../tracking.md`

Execution inputs in the repository that must be included in the disposable transfer:

- `research/publication_feasibility/dataset/candidate_manifest.jsonl` (the harness uses its candidate ID and repository URL; its revision/status entries are known to be stale and must not be used to infer commits or edited).
- `research/publication_feasibility/experiments/`: `validate_candidate.py`, `oracle_runner.py`, `reintroduction_runner.py`, `reproduction_runner.py`, `_common.py`, `environment_capture.py`, and `preflight_case.py`.
- `research/publication_feasibility/experiments/preflight_fixtures/OAAG-MCP-REQUIRED-003/` with an **empty** `fixed.sftrace/` destination for the reviewer's newly captured trace.
- `research/publication_feasibility/preflight/commands/`: `fixed-upstream-tests.json`, `fixed-oracle.json`, `buggy-oracle.json`, `capture-fixed.json`, `replay-fixed.json`, and `replay-buggy.json`.
- `research/publication_feasibility/preflight/environment/`: `README.md`, `Dockerfile`, `pyproject.toml`, `uv.lock`, `source/`, and `stepfork_src/`.
- Optional preserved source checkout: `research/publication_feasibility/preflight/source_repositories/openai-agents-python.git/`. If using it, verify its origin and exact objects; otherwise fetch from the canonical URL below.
- `research/publication_feasibility/preflight/evidence/source-review/` contains source documents for the later unblinded comparison; do not inspect outcome-bearing evidence before preregistration.

The original author-run report is `research/publication_feasibility/preflight/single_case_report.md`; the original artifact index is `research/publication_feasibility/preflight/evidence_index.md`. Both are Stage 2 materials.

## Verify the reviewer-side SHA-256 manifest

The manifest has repository-root-relative paths and covers 303 evidence/support files, including the author raw evidence, environment inputs, command JSON, preserved bare repository files, trace fixture, harness scripts, candidate report, evidence index, and candidate manifest. It supplements the original per-file and per-run hashes; it does not authenticate authorship.

After Stage 2, from the root of the separate, complete author snapshot (not the reviewer execution workspace), run this before opening hashed content:

```sh
AUTHOR_SNAPSHOT=/path/to/complete/author-snapshot
cd "$AUTHOR_SNAPSHOT"
sha256sum -c research/publication_feasibility/preflight/independent_replication/sdk/author_evidence_SHA256SUMS >/dev/null
```

Require exit status 0. Suppressing output avoids printing result-bearing filenames. If any listed path is missing or any digest mismatches, stop, preserve the received snapshot, and report the exact failure; do not regenerate or edit the manifest. This full-bundle check requires all manifest-listed files to be present. Keep the snapshot read-only and separate from the reviewer’s capture/replay files.

## Environment prerequisites

- Linux host with Docker and `git`; record Docker version, host details, and daemon security context. Docker is not a complete security boundary.
- CPython 3.11.18 image: `python:3.11-slim@sha256:61e01f72680f86a5279ad510818ab7b2ee9f049822589d4e34e33e044360356c`.
- uv 0.9.4 and the existing locked environment. The recorded `environment/uv.lock` SHA-256 is `3ecf6bba1d717204595a3a0db63a5850e9e8f7efdad033b9b83e7178d4cbce2b`.
- Important locked direct versions include `openai-agents==0.8.3`, `openai==2.9.0`, `mcp==1.26.0`, `pydantic==2.12.3`, `pytest==8.4.1`, and `pytest-asyncio==1.1.0`. Preserve the full transitive lock; do not re-resolve it.
- The packaged StepFork source is from commit `df8db5e00cc65aacda0982c2174b002ed4d601ec`; `environment/stepfork-src.tar` SHA-256 is `9cf948e4b2659b223970eb744a27a665de9e5d1bd80ab662112fed1b8ec4838f`.
- Network may be needed to obtain the exact base image, package inputs, or Git history. Candidate execution itself is performed by the harness in restricted containers with network disabled; no credentials, live model, or remote MCP service are required.

Do **not** run `uv lock`: it re-resolves dependencies and changes the environment being assessed. Do not run candidate code on the host. Record the rebuilt local image ID and environment package freeze in reviewer evidence.

## Source checkout and environment construction

Use a clean disposable copy of the research workspace. The reviewer’s evidence root must be new and must not point into `preflight/evidence/`.

Set paths in one shell session:

```sh
ROOT=/path/to/clean/replication-workspace
REPO=/path/to/replication-input/openai-agents-python.git
EVIDENCE=/path/to/reviewer-evidence/REPLACE_WITH_REVIEWER_ID
if [ -e "$EVIDENCE" ]; then
  printf '%s\n' "Reviewer evidence path already exists; choose a new path." >&2
  exit 1
fi
mkdir -p "$EVIDENCE"
```

Use the supplied verified bare clone or create a separate source clone. If creating a new clone, set `REPO` to a nonexistent path first. The recorded source-fetch procedure is:

```sh
git clone --bare --no-tags \
  https://github.com/openai/openai-agents-python.git \
  "$REPO"
git --git-dir="$REPO" \
  fetch --depth=1 origin \
  refs/tags/v0.8.2:refs/tags/v0.8.2
git --git-dir="$REPO" \
  cat-file -e '3a5e6fe4b8c7ff72a372f582306d4774bd8f7e42^{commit}'
git --git-dir="$REPO" \
  cat-file -e '2531843df82762d9c9532c66a5dd7e2a7d62705b^{commit}'
```

Confirm the origin is the canonical repository and record commit identities/ancestry. Candidate code is not executed by fetching or inspecting Git objects.

From the disposable workspace, verify the existing lock and build the recorded image without changing or resolving the lock:

```sh
cd "$ROOT/research/publication_feasibility/preflight/environment"
sha256sum uv.lock
docker build --pull=false -f Dockerfile -t stepfork-mcp-preflight:replication .
IMAGE="$(docker image inspect --format '{{.Id}}' stepfork-mcp-preflight:replication)"
docker image inspect --format '{{.Id}}' stepfork-mcp-preflight:replication
```

If the exact base image is not local, record any network use to fetch that image by digest. Capture the resolved package inventory into the reviewer evidence directory, using the existing immutable image:

```sh
docker run --rm --network=none --read-only \
  --tmpfs=/tmp:rw,nosuid,nodev,size=512m \
  --env=UV_CACHE_DIR=/tmp/uv-cache \
  "$IMAGE" \
  uv pip freeze --python /opt/agents/.venv/bin/python \
  > "$EVIDENCE/environment-freeze.txt"
```

Build and image commands are from the existing SDK environment guide. Do not execute `uv lock`, alter the lock, overwrite an existing local image tag that belongs to another run, or reuse author evidence paths.

## Independent oracle assessment

Before reading Stage 2 materials:

1. Read issue #2449, PR #2453, exact source at the listed commits, and the relevant maintainer test file `tests/mcp/test_client_session_retries.py`.
2. Independently define what inputs are invalid/valid, what counts as an SDK error, what observable session-call behavior is required, how arguments must be preserved, and how errors propagate.
3. Decide whether the issue, source contract, and upstream tests support your oracle. Explain why the oracle is independent of StepFork and whether it shares code or assumptions with the replay test.
4. Record the oracle, negative/valid control, expected buggy/fixed predictions, and unresolved assumptions in the **pre-execution** portion of `reviewer_form.md`, with a timestamp, before running the preflight or opening Stage 2 artifacts.

The subject is `_MCPServerWithClientSession.call_tool()` with an in-process counting session and a schema with a required field. The oracle must evaluate actual method behavior and session-boundary observations; replay completion alone is not correctness evidence.

## Reproduction and StepFork evaluation

Use the following commands only after saving the preregistered oracle. Run them from the clean disposable workspace. Every candidate execution requires `--execute-untrusted`; inspect the configured command and environment before acknowledging. The harness executes the source snapshot inside the restricted container, not on the host.

### A. Fixed upstream test

The maintainer test command is `python3 -m pytest -q tests/mcp/test_client_session_retries.py`. Create a reviewer-only argv file:

```sh
cat > "$EVIDENCE/fixed-tests.argv.json" <<'JSON'
["python3", "-m", "pytest", "-q", "tests/mcp/test_client_session_retries.py"]
JSON
```

Then run the fixed revision through the candidate validator:

```sh
python3 "$ROOT/research/publication_feasibility/experiments/validate_candidate.py" \
  --root "$ROOT" \
  --candidate-id OAAG-MCP-REQUIRED-003 \
  --phase fixed-check \
  --commit-sha 2531843df82762d9c9532c66a5dd7e2a7d62705b \
  --image "$IMAGE" \
  --command-json "$EVIDENCE/fixed-tests.argv.json" \
  --repository "$REPO" \
  --evidence-root "$EVIDENCE" \
  --execute-untrusted
```

### B. Independent behavioral-oracle executions

Inspect `oracle_runner.py` and its command inputs before use. The supplied fixed and buggy argv files invoke the existing local boundary harness; independently decide whether that harness implements the oracle you preregistered. Preserve all outputs, including nonzero exits.

```sh
ORACLE_RUNNER="$ROOT/research/publication_feasibility/experiments/oracle_runner.py"
COMMANDS="$ROOT/research/publication_feasibility/preflight/commands"

python3 "$ORACLE_RUNNER" \
  --root "$ROOT" \
  --candidate-id OAAG-MCP-REQUIRED-003 \
  --commit-sha 2531843df82762d9c9532c66a5dd7e2a7d62705b \
  --image "$IMAGE" \
  --oracle-command-json "$COMMANDS/fixed-oracle.json" \
  --repository "$REPO" \
  --evidence-root "$EVIDENCE" \
  --execute-untrusted

python3 "$ORACLE_RUNNER" \
  --root "$ROOT" \
  --candidate-id OAAG-MCP-REQUIRED-003 \
  --commit-sha 3a5e6fe4b8c7ff72a372f582306d4774bd8f7e42 \
  --image "$IMAGE" \
  --oracle-command-json "$COMMANDS/buggy-oracle.json" \
  --repository "$REPO" \
  --evidence-root "$EVIDENCE" \
  --execute-untrusted
```

### C. Capture and regression evaluation

Capture a new trace from the fixed revision using the supplied capture command. Do not use the author trace as the reviewer trace.

```sh
VALIDATOR="$ROOT/research/publication_feasibility/experiments/validate_candidate.py"
COMMANDS="$ROOT/research/publication_feasibility/preflight/commands"
REINTRODUCER="$ROOT/research/publication_feasibility/experiments/reintroduction_runner.py"

python3 "$VALIDATOR" \
  --root "$ROOT" \
  --candidate-id OAAG-MCP-REQUIRED-003 \
  --phase trace \
  --commit-sha 2531843df82762d9c9532c66a5dd7e2a7d62705b \
  --image "$IMAGE" \
  --command-json "$COMMANDS/capture-fixed.json" \
  --repository "$REPO" \
  --evidence-root "$EVIDENCE" \
  --execute-untrusted
```

Read the trace output path from the new run's `validation_event.json`. In the **disposable workspace only**, place that reviewer-generated bundle at:

`$ROOT/research/publication_feasibility/experiments/preflight_fixtures/OAAG-MCP-REQUIRED-003/fixed.sftrace/`

Set `TRACE_OUTPUT` to the trace bundle path from that run and stage it with:

```sh
TRACE_OUTPUT=/path/from/reviewer/validation_event.json/fixed.sftrace
FIXTURE="$ROOT/research/publication_feasibility/experiments/preflight_fixtures/OAAG-MCP-REQUIRED-003/fixed.sftrace"
if [ -e "$FIXTURE" ]; then
  printf '%s\n' "Fixture destination already exists; stop without overwriting it." >&2
  exit 1
fi
mkdir -p "$(dirname "$FIXTURE")"
cp -a "$TRACE_OUTPUT" "$FIXTURE"
```

Require that the destination does not already exist. If it does, stop and inspect the disposable workspace; do not overwrite or move an unknown fixture. Preserve the trace's complete directory structure and record its digest.

Run fixed replay, then reintroduce the exact v0.8.2 release against that reviewer trace:

```sh
python3 "$VALIDATOR" \
  --root "$ROOT" \
  --candidate-id OAAG-MCP-REQUIRED-003 \
  --phase fixed-check \
  --commit-sha 2531843df82762d9c9532c66a5dd7e2a7d62705b \
  --image "$IMAGE" \
  --command-json "$COMMANDS/replay-fixed.json" \
  --repository "$REPO" \
  --evidence-root "$EVIDENCE" \
  --execute-untrusted

python3 "$REINTRODUCER" \
  --root "$ROOT" \
  --candidate-id OAAG-MCP-REQUIRED-003 \
  --buggy-commit-sha 3a5e6fe4b8c7ff72a372f582306d4774bd8f7e42 \
  --image "$IMAGE" \
  --reintroduction-command-json "$COMMANDS/replay-buggy.json" \
  --repository "$REPO" \
  --evidence-root "$EVIDENCE" \
  --execute-untrusted
```

The common protocol calls for three deterministic repetitions where appropriate. Preserve each attempt in the reviewer evidence root; do not overwrite earlier runs. For every run, assess replay completion, trace fidelity, behavioral correctness under your oracle, and target-specific regression detection separately.

## Evidence to return

Return the following under a new `reviewer_submissions/sdk/<reviewer-id>/` directory; do not create or populate that directory on behalf of the reviewer:

- Completed `reviewer_form.md`, including the preregistered oracle/predictions, source verification, conflicts, deviations, limitations, and final decision.
- Exact commands/argv, working directories, timestamps, exit statuses, stdout/stderr, and preserved failed attempts.
- Source verification record: canonical repository URL, full SHAs, commit/tag/parent checks, package metadata, relevant source/test paths.
- Environment record: host and Docker details, image ID, build output, full package freeze, lockfile SHA-256, network/privilege settings, and any deviation.
- Reviewer-generated oracle observations for buggy and fixed revisions, including actual input/arguments, session call counts, errors, and valid-control behavior.
- New `.sftrace` directory with its manifest/integrity/redaction metadata, trace digest, capture run metadata, fixed replay evidence, and exact buggy-reintroduction evidence.
- A new SHA-256 manifest covering all reviewer-generated evidence and a successful manifest verification record.
- A concise assessment that separates author evidence from reviewer-produced evidence and explains disagreements or incomplete stages.

Do not edit `single_case_report.md`, `evidence_index.md`, original `preflight/evidence/`, original `commands/`, original `environment/`, the original candidate manifest, production code, or tests.

## Independence and conflicts declaration

The reviewer must declare:

- Whether they authored, executed, advised on, or otherwise participated in the original experiment.
- Any collaboration, prior knowledge, financial/professional interest, or other conflict that could affect independence.
- Any author assistance, debugging help, or access to outcome-bearing material before preregistration.
- Whether they independently inspected the source and derived the oracle, or relied on the author's report/harness.
- Any protocol, environment, revision, or command deviations.

Documentation review alone is not independent replication. If the reviewer participated in the original experiment, disclose that and do not classify the work as independent replication.

## Author-run versus reviewer outcomes

The existing SDK preflight report records an **author-run CONDITIONAL PASS** and says independent review remains pending. That status is not a reviewer result, does not fill any reviewer-form field, and does not establish that the reviewer’s oracle or run will agree. No independent reviewer outcome is known or asserted in this handoff. The reviewer and study adjudicator must assess and record any new result; do not mark the case VALIDATED automatically.
