# crewAI mixed-response dispatch replication instructions

Follow `../replication_protocol.md`. Do not edit the existing `preflight/crewai/` evidence or harness.

## Before execution: provenance and oracle

Inspect the upstream issue and PR, their patch/source history, exact selected commits, and package metadata. The issue refers to crewAI 1.10.1 while the selected revision pair is 1.14.4a1. The existing source audit records issue-linked commit `cd42bcf035c7e5b50ca6317da712d99394c75b44`, PR code-fix commit `edbe841fceaddf11cdedf626a5864b80d306863b` (parent `14c3963d2cbeda37ac30dba50a23c7e42c198d58`), and PR head `25c6dedeb0a9222b8b14398f22f7d8336174cd0b`. The integrated selected pair is below. Independently assess whether the selected pair implements the same defect before running anything. Do not silently substitute the issue-era version.

- Repository: https://github.com/crewAIInc/crewAI
- Issue: https://github.com/crewAIInc/crewAI/issues/4788
- PR: https://github.com/crewAIInc/crewAI/pull/5667
- Selected buggy SHA: `c7f01048b77b2600298ab2f776334034736c4d81`
- Selected fixed SHA: `9f132350379bd91ce53e8f69626042d091a36621`
- Reported selected version: 1.14.4a1; issue-linked version: 1.10.1
- Harness: `research/publication_feasibility/preflight/crewai/harness/case_harness.py`
- Oracle/control tests: `test_dispatch_contract.py`
- Trace regression test: `test_trace_regression.py`
- Lock: `harness/environment/uv.lock`

Before opening the author reports and raw evidence, state what a mixed text-plus-tool-call response should do, how you will verify it, and which failure modes would fail the oracle.

## Environment and commands

The author-run environment used Python 3.12.16, uv 0.14.0, crewAI 1.14.4a1, LiteLLM 1.83.7, OpenAI 2.30, Anthropic 0.73.0, pytest 9.1.1, and StepFork 0.3.1. Its lock contains an explicit `python-dotenv==1.2.2` override for a LiteLLM metadata conflict; inspect the lock and record it rather than silently dropping it. Follow the commands from `preflight/crewai/reproduction_report.md` in an isolated Docker container. The recorded setup from the StepFork repository root is:

```sh
docker build -t crewai-preflight-base \
  -f research/publication_feasibility/preflight/crewai/harness/Dockerfile \
  research/publication_feasibility/preflight/crewai/harness
docker volume create crewai-preflight-work
docker run -d --name crewai-preflight-exec --network bridge --read-only \
  --tmpfs /tmp:rw,noexec,nosuid,size=64m,uid=65532,gid=65532 \
  --mount type=volume,src=crewai-preflight-work,dst=/home/preflight/work \
  --cap-drop ALL --security-opt no-new-privileges \
  --pids-limit 512 --memory 6g --cpus 2 \
  crewai-preflight-base sleep infinity
```

Inside that container during setup:

```sh
git clone https://github.com/crewAIInc/crewAI.git /home/preflight/work/upstream
git -C /home/preflight/work/upstream worktree add \
  /home/preflight/work/crewai-buggy c7f01048b77b2600298ab2f776334034736c4d81
git -C /home/preflight/work/upstream worktree add \
  /home/preflight/work/crewai-fixed 9f132350379bd91ce53e8f69626042d091a36621
UV_CACHE_DIR=/home/preflight/work/.uv-cache UV_NATIVE_TLS=true \
UV_CONCURRENT_DOWNLOADS=4 UV_LINK_MODE=copy \
  uv sync --locked --no-install-project \
  --project /home/preflight/work/harness/environment
```

After locked dependency setup, disconnect setup networking and install the preserved StepFork snapshot plus fixed local package without dependency resolution:

```sh
docker network disconnect bridge crewai-preflight-exec
UV_OFFLINE=true uv pip install --offline \
  --python /home/preflight/work/harness/environment/.venv/bin/python \
  --no-deps --no-build-isolation /home/preflight/work/stepfork-source
UV_OFFLINE=true uv pip install --offline --no-sources \
  --python /home/preflight/work/harness/environment/.venv/bin/python \
  --no-deps --no-build-isolation \
  /home/preflight/work/crewai-fixed/lib/crewai
```

With the fixed revision installed, capture and execute the recorded tests:

```sh
cd /home/preflight/work/harness
/home/preflight/work/harness/environment/.venv/bin/python case_harness.py capture \
  --trace /tmp/fixed_trace.sftrace \
  --expected /tmp/fixed_expected.json
/home/preflight/work/harness/environment/.venv/bin/python case_harness.py probe \
  --assert-correct
CREWAI_TRACE_PATH=/tmp/fixed_trace.sftrace \
CREWAI_EXPECTED_PATH=/tmp/fixed_expected.json \
  /home/preflight/work/harness/environment/.venv/bin/python -m pytest \
  -q -s test_dispatch_contract.py test_trace_regression.py
```

Reinstall the exact buggy checkout and run the same probe and regression tests:

```sh
uv pip install --offline --no-sources --reinstall-package crewai \
  --python /home/preflight/work/harness/environment/.venv/bin/python \
  --no-deps --no-build-isolation \
  /home/preflight/work/crewai-buggy/lib/crewai
```

With the buggy revision installed, run:

```sh
/home/preflight/work/harness/environment/.venv/bin/python case_harness.py probe
CREWAI_TRACE_PATH=/tmp/fixed_trace.sftrace \
CREWAI_EXPECTED_PATH=/tmp/fixed_expected.json \
  /home/preflight/work/harness/environment/.venv/bin/python -m pytest \
  -q -s test_dispatch_contract.py test_trace_regression.py
```

The original setup sets environment variables listed in `environment_manifest.json`; copy harness and StepFork snapshot inputs into your disposable volume as described in `reproduction_report.md`. Change container, volume, and reviewer output names to avoid collisions; preserve exact commands used. Repeat deterministic fixed and buggy tests at least three times, keeping each output separately. Run the upstream named LLM handler tests from the report only if you can reproduce the stated `PYTHONPATH` and import-mode settings.

## Post-preregistration outcome reference

Open only after the reviewer has recorded an independently derived oracle and predictions. The author oracle checks that the `search(q="x")` tool is called exactly once, the tool result is propagated, and the second model response becomes the final response; it also covers text-only, ordering, and error controls. The author report says fixed tests pass and buggy tests fail. It does not claim full `Agent.kickoff` or remote-model validation.

## REVIEWER PREPARATION GAP

The reported 1.10.1-to-1.14.4a1 connection is documented but remains a provenance judgment that the independent reviewer must assess. The recorded dependency override is case-specific. Environment-lock reproducibility does not establish that the issue-era defect and selected pair are equivalent; stop if source/patch evidence does not support that link.
