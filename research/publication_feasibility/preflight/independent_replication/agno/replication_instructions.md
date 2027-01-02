# Agno multi-passage retrieval replication instructions

Follow `../replication_protocol.md`. Do not modify the original files in `research/publication_feasibility/preflight/agno/`; all outputs belong in your reviewer submission.

## Before execution: independent assessment

Inspect the upstream issue context available through [PR #11171](https://github.com/agno-agi/agno/pull/11171), the upstream repository, exact source revisions, and the reproduced test. Before reading the outcome reference below or opening the original reports/raw outputs, write your own interpretation, oracle, and predictions in the reviewer form.

- Repository: https://github.com/agno-agi/agno
- Buggy SHA: `b8d8bcc7130dcab98e0194056eb9a2b2eb08c21e`
- Fixed SHA: `940065bcd2c28e49d018b1208e3310852634127f`
- Reported package version: Agno 3.1.5
- PR code-fix commit: `d2d1d92c1548b990344a580e589f8504cc1db321` (parent `bd20cdd8c9428a12c96e05034b5cfad36ba08d3e`); branch-sync commit `6292181acbf838043e148ca28a2a0b578e9b0a15`; PR head/follow-up `6966210e87badc79978c1b417f8a1b7cd0533372`.
- Upstream regression reproduction: `research/publication_feasibility/preflight/agno/raw/evidence/source/upstream_reproduction.py`
- Case oracle/harness: `research/publication_feasibility/preflight/agno/harness/case_harness.py`
- StepFork regression test: `research/publication_feasibility/preflight/agno/harness/test_trace_regression.py`
- Environment lock: `research/publication_feasibility/preflight/agno/harness/environment/uv.lock`

## Environment and execution

The author-run setup used a digest-pinned Docker base, Python 3.12.16, uv 0.14.0, pytest 9.1.1, and StepFork 0.3.1. Reconstruct the lock in an isolated container and record the rebuilt image ID and all environment details. The exact commands below are the ones recorded in `reproduction_report.md`; substitute only unique temporary container/image names if needed, and document that deviation.

From the StepFork repository root:

```sh
docker build -f research/publication_feasibility/preflight/agno/harness/Dockerfile \
  -t agno-preflight-base:replica .
docker run -d --name agno-preflight-setup --network bridge \
  --memory 6g --cpus 2 --pids-limit 512 --cap-drop ALL \
  --security-opt no-new-privileges agno-preflight-base:replica sleep infinity
docker exec --user 65532:65532 agno-preflight-setup \
  python -m pip install --user --no-warn-script-location uv==0.14.0
docker cp research/publication_feasibility/preflight/agno/harness/environment \
  agno-preflight-setup:/tmp/
docker cp research/publication_feasibility/preflight/agno/raw/stepfork-source-snapshot.tar.gz \
  agno-preflight-setup:/tmp/
docker exec --user 65532:65532 agno-preflight-setup sh -c \
  'mkdir -p /home/preflight/work/environment /home/preflight/work/stepfork &&
   cp -R /tmp/environment/. /home/preflight/work/environment/ &&
   tar -xzf /tmp/stepfork-source-snapshot.tar.gz -C /home/preflight/work/stepfork'
docker exec --user 65532:65532 agno-preflight-setup sh -c \
  'git clone --filter=blob:none --no-checkout https://github.com/agno-agi/agno.git /home/preflight/work/agno &&
   git -C /home/preflight/work/agno worktree add --detach /home/preflight/work/agno-buggy b8d8bcc7130dcab98e0194056eb9a2b2eb08c21e &&
   git -C /home/preflight/work/agno worktree add --detach /home/preflight/work/agno-fixed 940065bcd2c28e49d018b1208e3310852634127f'
```

Sync a separate environment for each revision and install the local packages from the worktrees:

```sh
docker exec --user 65532:65532 agno-preflight-setup sh -c \
  'UV_PROJECT_ENVIRONMENT=/home/preflight/work/venv-buggy \
   /home/preflight/.local/bin/uv sync --frozen --project /home/preflight/work/environment --no-install-project &&
   UV_PROJECT_ENVIRONMENT=/home/preflight/work/venv-fixed \
   /home/preflight/.local/bin/uv sync --frozen --project /home/preflight/work/environment --no-install-project &&
   /home/preflight/.local/bin/uv pip install --python /home/preflight/work/venv-buggy/bin/python --no-deps --no-build-isolation /home/preflight/work/agno-buggy/libs/agno /home/preflight/work/stepfork &&
   /home/preflight/.local/bin/uv pip install --python /home/preflight/work/venv-fixed/bin/python --no-deps --no-build-isolation /home/preflight/work/agno-fixed/libs/agno /home/preflight/work/stepfork'
```

The existing reproduction procedure commits the prepared container and executes candidate code offline:

```sh
docker commit agno-preflight-setup agno-preflight-runtime:replica
docker run -d --name agno-preflight-runtime-run --network none --read-only \
  --tmpfs /tmp:rw,noexec,nosuid,size=64m,uid=65532,gid=65532 \
  --memory 6g --cpus 2 --pids-limit 512 --cap-drop ALL \
  --security-opt no-new-privileges --user 65532:65532 \
  agno-preflight-runtime:replica sleep infinity
docker cp research/publication_feasibility/preflight/agno/raw/evidence/source/upstream_reproduction.py \
  agno-preflight-runtime-run:/tmp/
docker cp research/publication_feasibility/preflight/agno/harness/case_harness.py \
  agno-preflight-runtime-run:/tmp/
docker cp research/publication_feasibility/preflight/agno/harness/test_trace_regression.py \
  agno-preflight-runtime-run:/tmp/
docker exec --user 65532:65532 agno-preflight-runtime-run sh -c \
  'mkdir -p /tmp/harness-run &&
   cp /tmp/case_harness.py /tmp/harness-run/case_harness.py &&
   cp /tmp/test_trace_regression.py /tmp/harness-run/test_trace_regression.py'
docker exec --user 65532:65532 agno-preflight-runtime-run \
  /home/preflight/work/venv-buggy/bin/python /tmp/upstream_reproduction.py
docker exec --user 65532:65532 agno-preflight-runtime-run \
  /home/preflight/work/venv-fixed/bin/python /tmp/upstream_reproduction.py
docker exec --user 65532:65532 agno-preflight-runtime-run \
  /home/preflight/work/venv-fixed/bin/python /tmp/harness-run/case_harness.py capture \
  --trace /tmp/fixed_trace.sftrace --expected /tmp/fixed_expected.json
```

The recorded procedure copies the harness files into `/tmp/harness-run` before capture, then runs the trace test in both environments:

```sh
docker exec --user 65532:65532 agno-preflight-runtime-run sh -c \
  'cd /tmp/harness-run &&
   AGNO_TRACE_PATH=/tmp/fixed_trace.sftrace AGNO_EXPECTED_PATH=/tmp/fixed_expected.json \
   /home/preflight/work/venv-fixed/bin/python -m pytest -q -p no:cacheprovider test_trace_regression.py'
docker exec --user 65532:65532 agno-preflight-runtime-run sh -c \
  'cd /tmp/harness-run &&
   AGNO_TRACE_PATH=/tmp/fixed_trace.sftrace AGNO_EXPECTED_PATH=/tmp/fixed_expected.json \
   /home/preflight/work/venv-buggy/bin/python -m pytest -q -p no:cacheprovider test_trace_regression.py'
```

Preserve raw commands and all output. Use reviewer-specific container/image names and new trace/output paths so the author files are not changed. Confirm you have staged `case_harness.py` and `test_trace_regression.py` in `/tmp/harness-run` before invoking them. Repeat deterministic reproduction, fixed capture, and fixed/buggy regression checks at least three times, preserving each run separately.

## Post-preregistration outcome reference

Open only after saving your predictions. The author-run report states that the buggy reproduction returns only the first matching passage, while the fixed implementation returns both, including the later `AGENTIC` passage. Its independent oracle expects match offsets `[26, 22268]`, bounded readback, and unchanged payload. The report says the fixed trace regression passes all three parametrized checks and the buggy environment fails all three. Verify independently; successful replay alone does not establish correct retrieval.

## REVIEWER PREPARATION GAP

The original Dockerfile was updated after the author run to pin the observed Git and ca-certificates package versions, but that edited Dockerfile was not rebuilt. The author-used image is identified in `environment_manifest.json` and may not exist on a reviewer machine. Rebuilding is therefore not guaranteed bit-identical; record the rebuilt image and disclose differences. The setup also added `setuptools==80.9.0` to the lock after a build-backend dependency failure; do not omit or silently alter this override.
