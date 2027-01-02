# Independent replication: MCP required-parameter preflight

## Purpose and blinding

This package supports an independent review of candidate
`OAAG-MCP-REQUIRED-003`, concerning OpenAI Agents SDK issue #2449. It is a
tool-boundary SDK experiment, not a full agent/model or remote-MCP experiment.
This guide describes the claim, inputs, and reproducible procedure; it does
not treat the original author's interpretations as independently established.

For a blinded first pass, the coordinator should provide the reviewer this
directory, the listed source/environment/harness inputs, and a clean writable
copy of the package, but withhold `../single_case_report.md`, the prior
execution outputs under `../evidence/`, and the author trace fixture. The
coordinator should provide the `preflight_fixtures/` directory structure
without the original `fixed.sftrace` bundle. The reviewer should complete and
timestamp the corresponding sections of `reviewer_form.md` before those
author-run materials are made available. The reviewer should make a new trace
from their own run before consulting the original trace. After that first
pass is recorded, the coordinator may provide the report and raw author
evidence for the reviewer to compare. Do not edit or replace those originals.

The package is only a set of files until the coordinator transfers the
complete listed inputs. The reviewer must not rely on the original author's
unlisted local clone, Docker image, credentials, or shell history. If any
listed file is absent, record the gap and stop rather than reconstructing
undocumented state.

## Research question and expected behavior

Issue [#2449](https://github.com/openai/openai-agents-python/issues/2449)
reports that, for an MCP tool schema requiring `param_a`, a tool call with
arguments `{}` is forwarded to the MCP session. The issue's expected contract
is a clear local error before contacting the MCP server. The issue includes an
`Agent.run` example, but the preflight does not exercise that full path.

The prior preflight reports invoking the SDK's
`_MCPServerWithClientSession.call_tool()` directly with a local counting
session and the issue's required-parameter schema. The local session raises a
deterministic server-like missing-parameter error if called with `{}`. This
fixture makes calls observable without credentials, a model service, or a
remote MCP server.

The source diff shows required-field validation before `session.call_tool`.
The behavioral oracle under review is the exception plus the session call
count: the fixed implementation should reject locally with zero calls; the
buggy implementation should call once with `{}` and receive the fixture's
missing-parameter error. This oracle is separate from StepFork replay, but it
was authored for the preflight and needs independent assessment. Do not call
it independent merely because it uses a different function from replay.

## Exact source references

| Reference | Value |
|---|---|
| Repository | <https://github.com/openai/openai-agents-python> |
| Issue | <https://github.com/openai/openai-agents-python/issues/2449> |
| Fix PR | <https://github.com/openai/openai-agents-python/pull/2453> |
| Issue-reported buggy release | `v0.8.2`, commit `3a5e6fe4b8c7ff72a372f582306d4774bd8f7e42` |
| Buggy first parent of fix PR | `9e812de8abd136dac302a2095e68ec1d99bb465f` |
| Fix PR head | `6f31d49fb62111c371271decac8897f870f8d0f9` |
| Fixed merge | `2531843df82762d9c9532c66a5dd7e2a7d62705b` |

The fix commit's first parent is the buggy PR parent. The issue-reported
`v0.8.2` tag resolves to the stated buggy SHA, is an ancestor of that parent,
and its `src/agents/mcp/server.py` is byte-identical to the buggy parent's
file. The relevant fix adds `_validate_required_parameters()` before the
session call; PR tests assert zero calls for missing required arguments and
one call for valid arguments.

Verify these facts yourself from GitHub and Git objects. The prior source
responses, patch, source files, tag check, and local ancestry check are
available under `../evidence/source-review/`. Useful fixed SHA-256 references
are recorded in `../evidence_index.md`, including the issue response
(`9e196db81548f0b90a19aa6275d6e9e92f2d6d4aefbe88576b83390ceef4d158`), PR
diff (`059f392bf94f17f5ccbc26ec632e4f10ca7c805730f03b6d207a9f2fca0bed7c`),
buggy source (`9ecc2b8abc686f71206e2d692df7fe31f3faf2199ce2ef72643315d8f826a178`),
fixed source (`b0113f41d10834e4cf86369e234c289c9ba974c48b89d4443c1a67f59421d195`),
and maintainer test file
(`0d766b1ad263d9407fa7d37995c84580809a7dbc42f8fc57493751340ea3d899`).

**Manifest caution:** the existing candidate record is intentionally
unchanged and stale: its exact commit fields are null and its prose gives an
older release/fix reference. Do not use it to infer revisions or silently
correct it. The harness reads it to resolve the candidate ID and canonical
repository URL only. Use the full hashes in this guide and verify them against
the primary source before execution.

## Files required for a clean reproduction

Run from the root of a clean, disposable copy of the StepFork research
workspace. The following inputs must be included in the transferred package:

- `research/publication_feasibility/dataset/candidate_manifest.jsonl`
- `research/publication_feasibility/experiments/` including
  `validate_candidate.py`, `oracle_runner.py`, `reintroduction_runner.py`,
  `reproduction_runner.py`, `_common.py`, `environment_capture.py`,
  `preflight_case.py`, and an empty `preflight_fixtures/` directory tree
- `research/publication_feasibility/preflight/commands/`
- `research/publication_feasibility/preflight/environment/`, including
  `Dockerfile`, `pyproject.toml`, `uv.lock`, and `stepfork_src/`
- `research/publication_feasibility/preflight/independent_replication/`
- `research/publication_feasibility/preflight/evidence/source-review/` for
  primary-source comparison (not required to execute the experiment)

The lock file SHA-256 recorded by the author is
`3ecf6bba1d717204595a3a0db63a5850e9e8f7efdad033b9b83e7178d4cbce2b`.
The StepFork source archive hash is
`9cf948e4b2659b223970eb744a27a665de9e5d1bd80ab662112fed1b8ec4838f`.
Check the transferred files against `../evidence_index.md` before use.

The harness also needs a local bare clone of the upstream repository containing
both historical commits. To obtain it, allow network access for this source
fetch only; candidate code is not executed by cloning or fetching:

```sh
git clone --bare --no-tags \
  https://github.com/openai/openai-agents-python.git \
  /path/to/replication-input/openai-agents-python.git
git --git-dir=/path/to/replication-input/openai-agents-python.git \
  fetch --depth=1 origin \
  refs/tags/v0.8.2:refs/tags/v0.8.2
git --git-dir=/path/to/replication-input/openai-agents-python.git \
  cat-file -e '3a5e6fe4b8c7ff72a372f582306d4774bd8f7e42^{commit}'
git --git-dir=/path/to/replication-input/openai-agents-python.git \
  cat-file -e '2531843df82762d9c9532c66a5dd7e2a7d62705b^{commit}'
```

Confirm the origin is the canonical repository. The harness refuses an origin
mismatch. Do not check out or modify the upstream repository; it materializes
read-only Git archive snapshots for execution.

## Environment and isolation

The pinned environment uses:

- CPython `3.11.18`, from
  `python:3.11-slim@sha256:61e01f72680f86a5279ad510818ab7b2ee9f049822589d4e34e33e044360356c`
- uv `0.9.4`
- `openai-agents==0.8.3`, `openai==2.9.0`, `mcp==1.26.0`,
  `pydantic==2.12.3`, `pytest==8.4.1`, and `pytest-asyncio==1.1.0`
- The complete transitive dependency lock in `environment/uv.lock`
- The StepFork source archive from commit
  `df8db5e00cc65aacda0982c2174b002ed4d601ec`

From the copied package's environment directory, verify the lock hash, then
build without resolving or changing the lock:

```sh
cd /path/to/replication-workspace/research/publication_feasibility/preflight/environment
sha256sum uv.lock
docker build --pull=false -f Dockerfile -t stepfork-mcp-preflight:replication .
docker image inspect --format '{{.Id}}' stepfork-mcp-preflight:replication
```

If the pinned base image is not present locally, pulling it by the exact digest
requires network access. Record the Docker version, image ID, build output,
and package freeze output in the reviewer's separate evidence directory. A
freeze can be captured without network access after the image build:

```sh
docker run --rm --network=none --read-only \
  --tmpfs=/tmp:rw,nosuid,nodev,size=512m \
  --env=UV_CACHE_DIR=/tmp/uv-cache \
  "$(docker image inspect --format '{{.Id}}' stepfork-mcp-preflight:replication)" \
  uv pip freeze --python /opt/agents/.venv/bin/python
```

**Do not run `uv lock`** during reproduction; doing so re-resolves dependencies
and changes the environment being tested.

The harness runs candidate commands in Docker with networking disabled, a
read-only source mount copied into ephemeral container storage, a read-only
container root, dropped capabilities, no-new-privileges, and resource limits.
It captures outputs before cleanup. Docker is not a complete security
sandbox; reviewers must inspect their Docker daemon and environment. Do not
provide API credentials or unrelated secrets. No external service or model
configuration is required.

## Execute in a separate evidence area

All commands below are run from a clean disposable copy of the StepFork
workspace. Set paths for that copy, the bare upstream clone, and a new,
reviewer-specific evidence root. Do not point `EVIDENCE` at the original
author evidence directory.

```sh
ROOT=/path/to/replication-workspace
REPO=/path/to/replication-input/openai-agents-python.git
EVIDENCE=/path/to/reviewer-evidence/reviewer-001
IMAGE="$(docker image inspect --format '{{.Id}}' stepfork-mcp-preflight:replication)"
mkdir -p "$EVIDENCE"
```

Use a unique evidence path for the reviewer and keep these variables in the
same shell session for the commands below.

Every execution requires the explicit `--execute-untrusted` acknowledgement.
This runs the exact historical repository snapshot in the restricted
container; it does not install dependencies or run candidate setup scripts
on the host. Review the command and environment before acknowledging.
Preserve each generated `validation_event.json`, `execution/run.json`,
stdout, stderr, output files, and hashes.

### Source and maintainer test

Independently verify the issue, PR, tag, first-parent relationship, and source
diff before running candidate code. The upstream fixed test command is:

```text
python3 -m pytest -q tests/mcp/test_client_session_retries.py
```

Create a new argv JSON file in the reviewer's evidence area (do not overwrite
the package's commands), containing:

```json
["python3", "-m", "pytest", "-q", "tests/mcp/test_client_session_retries.py"]
```

Create it as `"$EVIDENCE/fixed-tests.argv.json"`:

```sh
cat > "$EVIDENCE/fixed-tests.argv.json" <<'JSON'
["python3", "-m", "pytest", "-q", "tests/mcp/test_client_session_retries.py"]
JSON
```

Then invoke:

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

The maintainer test is corroborating evidence, not the independent oracle by
itself. A zero exit status alone is not proof of correct behavior.

### Behavioral oracle on fixed and buggy revisions

Use the supplied argv files `preflight/commands/fixed-oracle.json` and
`preflight/commands/buggy-oracle.json` with
`experiments/oracle_runner.py`. Run the fixed command at the fixed merge SHA
and the buggy command at the exact v0.8.2 SHA. Both invocations use the same
`--root`, `--repository`, `--image`, `--evidence-root`, candidate ID, and
explicit execution acknowledgement as above:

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

The oracle's predicted observations are:

- Fixed: a local SDK `UserError`; the counting session records zero calls.
- Buggy: one `example_tool` call with `{}`; the local fixture reports the
  issue-equivalent missing `param_a` error.

Treat these as predictions to test, not reviewer findings. Inspect the
oracle's source and decide whether the expected behavior is independently
justified by issue #2449, the maintainer tests, or other evidence. Record
whether the oracle and replay share assumptions or implementation.

### Capture a fresh trace, then replay

Use `preflight/commands/capture-fixed.json` with
`experiments/validate_candidate.py` at the fixed SHA and `--phase trace`.
Review the newly generated `execution/candidate-output/fixed.sftrace/` bundle
and record its actual events, inputs/outputs, call counts, and SHA-256. A new
capture has different run IDs/timestamps; do not expect its digest to match
any previously generated trace.

```sh
VALIDATOR="$ROOT/research/publication_feasibility/experiments/validate_candidate.py"
COMMANDS="$ROOT/research/publication_feasibility/preflight/commands"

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

The replay driver reads the fixture at:

```text
research/publication_feasibility/experiments/preflight_fixtures/
  OAAG-MCP-REQUIRED-003/fixed.sftrace/
```

After the fresh capture, install the reviewer's trace at the exact path above
in the **disposable replication copy only**. Do not put the author's trace in
the blinded workspace. This lets the existing `replay-fixed` and
`replay-buggy` argv files consume the reviewer's trace without altering
original evidence.

Read the exact `candidate-output/fixed.sftrace` path from the trace run's
`validation_event.json`; assign that path to `TRACE_OUTPUT`. In this
disposable copy, move the existing fixture aside and copy the fresh bundle
into place:

```sh
FIXTURE="$ROOT/research/publication_feasibility/experiments/preflight_fixtures/OAAG-MCP-REQUIRED-003/fixed.sftrace"
if [ -e "$FIXTURE" ]; then
  mv "$FIXTURE" "$EVIDENCE/author-fixture-copy.sftrace"
fi
mkdir -p "$(dirname "$FIXTURE")"
cp -a "$TRACE_OUTPUT" "$FIXTURE"
```

The blinded transfer should not contain the author fixture, so the `mv` branch
normally does nothing. If it does run, it must only move the copy inside the
disposable workspace to the separate evidence area. Keep the original
transferred package unchanged. Then run fixed replay and buggy reintroduction:

```sh
VALIDATOR="$ROOT/research/publication_feasibility/experiments/validate_candidate.py"
COMMANDS="$ROOT/research/publication_feasibility/preflight/commands"
REINTRODUCER="$ROOT/research/publication_feasibility/experiments/reintroduction_runner.py"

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

The trace/replay questions are specifically:

1. Does replay of the fixed behavior complete with local rejection and no MCP
   call?
2. Does the exact buggy implementation attempt an additional instrumented
   `call_tool` that the trace does not contain, and does StepFork reject it?
3. Does the separately run live buggy oracle agree that the faulty
   implementation calls once with `{}`?

Do not treat successful replay as an independent correctness oracle or as
proof of complete application instrumentation.

## Evidence and unblinding

Store reviewer outputs outside the original `preflight/evidence/` tree.
Retain failed attempts and setup errors; do not overwrite or delete them.
For each command, record timestamp, full commit SHA, image ID, host/runtime,
argv, exit code, duration, output hashes, and any deviation in the reviewer
form. The harness writes most process/environment metadata to
`execution/run.json`, but the reviewer remains responsible for preserving
evidence and adjudicating behavior.

After the reviewer has recorded an initial assessment, the coordinator may
unblind the following author materials, all read-only:

- `../single_case_report.md`
- `../evidence_index.md`
- `../evidence/source-review/`
- `../evidence/environment-build-001/`
- `../evidence/fixed-upstream-tests/`
- `../evidence/oracle-fixed/`
- `../evidence/buggy-oracle/` and `../evidence/buggy-release-082/`
- `../evidence/trace-capture/`, `../evidence/replay-fixed/`, and
  `../evidence/reintroduction/` plus
  `../evidence/reintroduction-release-082/`
- `../../experiments/preflight_fixtures/OAAG-MCP-REQUIRED-003/fixed.sftrace/`
  (the original replay fixture)
- `../evidence/` failure and setup records

The author's trace bundle is recorded as 2 events, 0 LLM calls, and 0 MCP
tool-call events; its digest is
`bf614e39747138a22d69c450ec44cb748705a8f4c92c7f0511518e35f6726970`.
The original oracle and reintroduction adjudication records say
`NOT_ADJUDICATED`/`NOT_RECORDED`. Compare exact artifacts and hashes; do not
replace the reviewer's records with the author's. The candidate remains
unvalidated until an independent review is completed and recorded. This
package makes no change to the existing candidate manifest or preflight
decision.

## Scope and known limitations to assess

- The experiment calls the SDK tool-boundary method directly. It does not
  execute `Agent.run`, use a live LLM, invoke a remote MCP service, or verify
  model planning behavior.
- The fixture simulates a server-side validation error; it is not an external
  side effect observed at a real service.
- The fixed trace contains no MCP tool-call event because fixed validation
  stops before the instrumented session boundary. The reintroduced call is
  expected to be an unexpected boundary call. Evaluate whether this is a
  meaningful trace-derived regression test for the stated research question.
- StepFork observes only the instrumented boundary. Replay completion does
  not establish that all application calls were captured.
- The separately implemented oracle was authored by the preflight
  implementer. Independent reviewer assessment is still required.
- After unblinding, review failed harness/setup attempts in context; do not
  silently discard them or reinterpret an infrastructure failure as a
  behavioral result.

## Decision recording

Complete `reviewer_form.md` without filling in missing evidence by inference.
The reviewer's recommendation must distinguish source validity, reproducible
bug/fix behavior, independent oracle adequacy, trace validity, and StepFork
detection. A technically reproducible run with a pending independent oracle
assessment or unresolved review requirement is not a PASS. Only the
independent reviewer and study adjudicator may update the review record; do
not change the candidate status as part of this package.
