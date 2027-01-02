# OpenAI Python streaming aggregation replication instructions

Follow `../replication_protocol.md`. Do not modify the existing `preflight/openai_python/` bundle, source SHAs, fixture, traces, or manifest.

## Before execution: provenance and independent oracle

Inspect issue #3201, PR #3425, relevant source history, the accumulator implementation, and upstream regression test. The issue refers to version 2.35.0; the selected revisions are reported as 3.13.0. The original provenance report says the faulty accumulator source is byte-identical between the issue-linked source and selected buggy source, and the selected fix is a direct child; verify both claims from upstream yourself and do not replace the selected revision pair.

- Repository: https://github.com/openai/openai-python
- Issue: https://github.com/openai/openai-python/issues/3201
- PR: https://github.com/openai/openai-python/pull/3425
- Buggy SHA: `f0fa922ef12f2c7329bcd8fc42e0cbb46f008ecb`
- Fixed SHA: `7e31f8cb87f43568952bb53287e7478d76db9224`
- Reported selected version: 3.13.0; issue-linked version: 2.35.0
- Issue-release tag commit: `c5cb54141eb5b613234967b9ef7a479b44297b17`
- The author's source audit records matching SHA-256 `23b07f0339d7670941984f0fb9abbb6b24d0531ea130811513c1584d09b67e3b` for `src/openai/lib/streaming/_deltas.py` at the issue release and selected buggy revision, and records the fixed revision as the buggy revision's direct child. Independently verify these relationships.
- PR source commits: `8a006bb32c326efb2ea3eb5a325955e69e5985e3` and `f1525081a937bbfb05b1862c354136d094dca2e2`; PR head `ac1c3c445261639676a69a956c1a22153ee16c7a`. The branch-sync ancestry is described in the existing provenance audit; independently inspect the graph rather than inferring from abbreviated labels.
- Harness: `research/publication_feasibility/preflight/openai_python/harness/stream_preflight.py`
- Frozen replay comparator: `harness/replay_check.py`
- Deterministic fixture: `raw/fixture.json`
- Dockerfile: `Dockerfile`
- Lock: `openai-python.uv.lock`; StepFork additions: `stepfork-runtime-requirements.txt`

Before reading the author oracle, write your own interpretation of logical call identity, chunk-to-argument reconstruction, duplicate/interleaved index handling, and expected buggy/fixed behavior in your reviewer form. The supplied case tests duplicate same-index entries and fragmented arguments; it does not claim coverage of interleaved distinct logical calls.

## Isolated environment and source setup

The author-run container used Python 3.12.16, uv 0.14.0, OpenAI Python 3.13.0, StepFork 0.3.1, a digest-pinned base image, and a local `httpx2.MockTransport`. Candidate runs used `--network none`. Use an isolated workspace; mount candidate and StepFork source read-only and direct new outputs to your reviewer-only directory. The commands below are based on `execution_log.md`; replace the reviewer workspace path only, record the exact resulting commands, and do not write into the original evidence bundle.

```sh
export WORK_ROOT=/tmp/openai-python-preflight-review-REPLACE_WITH_REVIEWER_ID
mkdir -p "$WORK_ROOT/stepfork-snapshot" "$WORK_ROOT/output/raw" "$WORK_ROOT/output/traces"
git clone --filter=blob:none --no-checkout https://github.com/openai/openai-python.git "$WORK_ROOT/upstream"
git -C "$WORK_ROOT/upstream" worktree add --detach "$WORK_ROOT/buggy" \
  f0fa922ef12f2c7329bcd8fc42e0cbb46f008ecb
git -C "$WORK_ROOT/upstream" worktree add --detach "$WORK_ROOT/fixed" \
  7e31f8cb87f43568952bb53287e7478d76db9224
tar -xzf research/publication_feasibility/preflight/agno/raw/stepfork-source-snapshot.tar.gz \
  -C "$WORK_ROOT/stepfork-snapshot"
docker build --pull=false --tag openai-python-preflight:py312 \
  --file research/publication_feasibility/preflight/openai_python/Dockerfile \
  research/publication_feasibility/preflight/openai_python
```

Mount the fixed checkout at `/src/fixed`, the candidate checkout selected for each run at `/src/VARIANT`, the StepFork snapshot at `/src/stepfork`, the original case bundle read-only at `/evidence`, and your output directory writable at `/out`. From `/src/fixed`, run the recorded locked setup:

```sh
uv sync --locked --no-install-project --no-default-groups
uv pip install --require-hashes --python /workenv/venv/bin/python \
  -r /evidence/stepfork-runtime-requirements.txt
uv pip freeze --python /workenv/venv/bin/python > /out/environment.lock
```

Use the existing image's UID/GID and read-only flags as recorded in `execution_log.md`; keep network disabled during candidate capture. The author run mounted the original package as `/evidence`; the instructions here require it be read-only and outputs go to `/out`. The author log does not provide a complete standalone command for initializing the named volume from a clean machine; see the preparation gap below and record the exact reviewer-specific setup.

## Capture and replay

`stream_preflight.py` reads `/evidence/raw/fixture.json` relative to the original evidence package. Its capture command was run for both `VARIANT=fixed` and `VARIANT=buggy`, with `N=2,3,4`; save to reviewer-only paths and use distinct labels. The recorded command shape is:

```sh
docker run --rm --user 1000:1000 --network none --read-only \
  --tmpfs /tmp:rw,noexec,nosuid,size=64m,uid=1000,gid=1000 \
  --volume openai-python-preflight-review:/workenv \
  --volume "$WORK_ROOT/VARIANT:/src/VARIANT:ro" \
  --volume "$WORK_ROOT/stepfork-snapshot:/src/stepfork:ro" \
  --volume "$PWD/research/publication_feasibility/preflight/openai_python:/evidence:ro" \
  --volume "$WORK_ROOT/output:/out:rw" \
  --workdir /evidence openai-python-preflight:py312 sh -c \
  'PYTHONPATH=/src/VARIANT/src:/src/stepfork/src:/evidence/harness \
   /workenv/venv/bin/python /evidence/harness/stream_preflight.py \
   --trace /out/traces/VARIANT-run-N.sftrace \
   --output /out/raw/VARIANT-run-N.json \
   --label VARIANT-run-N'
```

Create the reviewer output subdirectories before running. Execute this once per variant and repeat each deterministic capture three times. Preserve intended oracle failures as results; do not treat exit code 1 from an expected failing buggy assertion as an infrastructure failure.

For each fixed and buggy trace, run the replay comparator inside the same isolated container with the fixed environment and read-only source/evidence mounts. Save normalized output only to your output directory; the recorded comparator invocation is:

```sh
docker run --rm --user 1000:1000 --network none --read-only \
  --tmpfs /tmp:rw,noexec,nosuid,size=64m,uid=1000,gid=1000 \
  --volume openai-python-preflight-review:/workenv \
  --volume "$WORK_ROOT/VARIANT:/src/VARIANT:ro" \
  --volume "$WORK_ROOT/stepfork-snapshot:/src/stepfork:ro" \
  --volume "$PWD/research/publication_feasibility/preflight/openai_python:/evidence:ro" \
  --volume "$WORK_ROOT/output:/out:rw" \
  --workdir /evidence openai-python-preflight:py312 sh -c \
  'PYTHONPATH=/src/VARIANT/src:/src/stepfork/src:/evidence/harness \
   /workenv/venv/bin/python /evidence/harness/replay_check.py \
   --trace /out/traces/VARIANT-run-N.sftrace \
   --capture /out/raw/VARIANT-run-N.json \
   --output /out/raw/VARIANT-run-N-replay-normalized.json'
```

Record replay completion independently from oracle outcome. Frozen replay does not rerun the SDK accumulator.

## Post-preregistration outcome reference

Open only after saving your own oracle and predictions. The author oracle expects exactly one completed call at index 0, ID `functions.list_files:0`, name `list_files`, type `function`, and raw arguments ` {"path": "."}` that decode to `{"path": "."}`. It also checks the four exact fixture chunks, four argument deltas, one completed-arguments event, and one provider request. Author runs report fixed 3/3 oracle passes and buggy 3/3 failures; frozen replay completed and preserved both correct and incorrect results. Verify all of this independently.

## REVIEWER PREPARATION GAP

The captured commands used author-specific absolute paths and a Docker named volume. The author execution log does not include a complete standalone command sequence for initializing that volume from a clean machine; the `uv sync` and capture command shapes are recorded, but a reviewer must reconstruct volume setup from the Dockerfile and locks and disclose exact commands. The example here changes path/output locations for reviewer isolation; these path substitutions were not independently executed. Rebuilding may not produce an identical local image. Record exact image identity, environment freeze, and SHA-256 manifest for your own outputs.
