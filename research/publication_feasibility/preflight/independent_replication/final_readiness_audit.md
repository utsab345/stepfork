# Final independent-review readiness audit

**Audit scope:** reviewer preparation under `research/publication_feasibility/preflight/independent_replication/`. No candidate experiment was executed. Original case reports, traces, raw outputs, source checkouts, production source, and tests were not modified.

## Readiness summary

| Case | Readiness | Author experiment status | Independent status |
|---|---|---|---|
| SDK tool-boundary validation | **READY** | CONDITIONAL PASS | PENDING |
| Agno multi-passage retrieval | **READY WITH DISCLOSED GAPS** | CONDITIONAL PASS | PENDING |
| crewAI mixed-response dispatch | **READY WITH DISCLOSED GAPS** | CONDITIONAL PASS | PENDING |
| OpenAI Python stream aggregation | **NOT READY** | CONDITIONAL PASS | PENDING |

Readiness is a distribution assessment, not an experiment decision. The four author-run CONDITIONAL PASS decisions remain unchanged. No author-run result is counted as independent review or execution.

## 1. SDK: READY

The original SDK package has an evidence index with hashes for key source, environment, and patch files. Its `execution/run.json` records per-output SHA-256 values; all **60** artifact entries across run records were checked against their files and matched. The index and per-run hashes identify and verify those selected artifacts, but did not themselves provide one complete inventory checksum for every supporting file.

A separate reviewer-side manifest, `sdk/author_evidence_SHA256SUMS`, now covers **303 files**: the author evidence tree, commands, environment inputs, preserved bare repository files, fixed trace fixture, three harness scripts, candidate report, evidence index, and candidate manifest. It verifies successfully from the repository root. It does not modify or replace original hashes. The manifest provides snapshot integrity, not authorship authentication; reviewers must receive it through a trusted channel and verify it before use.

**Minimum before sending:** include the manifest with the SDK materials and instruct the reviewer to run its recorded `sha256sum -c` command before opening results. Keep the existing staged-disclosure instruction: preregister the oracle before sharing author outcomes. The preserved SDK guide and old form remain under `sdk/legacy_*`.

## 2. Agno: READY WITH DISCLOSED GAPS

The existing files provide enough detail to build a close independent reconstruction:

- Base image reference: `python:3.12-slim@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76`.
- Observed OS/runtime: Debian 13.8, Python 3.12.16, Docker 29.1.3, uv 0.14.0.
- Observed system packages: Git `1:2.47.3-0+deb13u1` and ca-certificates `20250419+deb13u1`.
- Dependency inputs: 43-package `harness/environment/uv.lock`, SHA-256 `5113750d7ed6cb41bc4e6636253829224b09fba25265a6b2ee6953349bfbe7bc`; direct pins include Agno 3.1.5 with SQLite, pytest 9.1.1, hatchling 1.27.0, and the explicit `setuptools==80.9.0` build-backend addition. Buggy/fixed package freezes are preserved.
- StepFork 0.3.1 source snapshot: SHA-256 `81326ec1ac1136b6894635157f00859274d16d673a4d01a56976092872f1971e`.
- Candidate revisions, setup/runtime networking, user, read-only root filesystem, capabilities, no-new-privileges, resource limits, tmpfs, environment variables, and execution procedure are recorded in the manifest, reproduction report, execution log, and inspect metadata.

**Exact-image limitation:** the tested local image ID is `sha256:5a345018dd73c801033c2600bbb80123aefdd6182bfecf399f873507916ed259`, but no portable image export is present. The inspect record has no registry digest. The current `harness/Dockerfile` and preserved `raw/evidence/environment/preflight.Dockerfile` are byte-identical (SHA-256 `80ebe6d32aa9019498a1652f36b0f1b922ce2af05ebbf9cfceff8cbf78c6bd3b`); the execution log explicitly says the package-version pinning edit happened after the run and that this Dockerfile was not rebuilt. Thus the original pre-edit Dockerfile is not preserved, and the updated Dockerfile **must not be claimed to recreate or identify the original runtime image**. The preserved `container-evidence.tar.gz` contains experiment evidence, not an OCI image export.

**Minimum before sending:** state prominently that a reviewer rebuild is a new, independently reconstructed image and require recording its image ID and package inventory. Provide the lock, freezes, snapshot, post-run Dockerfile, and inspect metadata together. If the study requires the *identical original image*, first obtain the original pre-edit Dockerfile/build record or a portable export of the original image; current evidence cannot establish bit-identical reconstruction.

## 3. crewAI: READY WITH DISCLOSED GAPS

The reviewer instructions make both assessment obligations explicit before execution:

- The issue links crewAI 1.10.1 (`cd42bcf035c7e5b50ca6317da712d99394c75b44`), whereas the selected buggy/fixed pair is 1.14.4a1 (`c7f01048b77b2600298ab2f776334034736c4d81` → `9f132350379bd91ce53e8f69626042d091a36621`). The reviewer must inspect the issue, PR/patch, ancestry, and selected source, decide whether the relation is defensible, and stop rather than substitute revisions if it is not.
- The lock carries `python-dotenv==1.2.2` as an explicit override for the recorded LiteLLM metadata conflict. The reviewer is instructed to inspect, preserve, and disclose this override rather than silently drop it.

**Minimum before sending:** retain these as mandatory pre-execution gates in the first-page instructions and reviewer form. Send the exact selected SHAs, issue-linked commit, PR fix commit, PR head, lock, and environment evidence together. Do not describe the 1.10.1 discrepancy as eliminated: the author evidence scopes the experiment to the 1.14.4a1 parent/fix pair, and an independent reviewer must reassess the connection.

## 4. OpenAI Python: NOT READY

The source and reproduction records establish the image recipe, fixed checkout lock, StepFork runtime requirements, named volume used by the author (`openai-python-preflight-20270102`), `/workenv` mount, capture container options, and candidate command. They do **not** record the clean-machine sequence that created and populated the named volume or launched the dependency-setup container. In particular, the available evidence does not establish the exact volume-creation/setup invocation, initial volume ownership/permissions, all setup mounts/network settings, or a complete captured command/output record for initializing the locked environment. The execution log begins with commands run “in the pinned container” and later shows the capture command mounting the already populated volume. No separate volume-initialization log is present in the case bundle.

The Dockerfile and `uv sync`/`uv pip` command fragments make a new setup inferable in broad outline, but an inferred sequence would be a newly authored procedure, not a reconstruction verified from the original run. The current `openai_python/replication_instructions.md` correctly labels this a preparation gap; its example path substitutions were not run.

**Minimum before sending:** obtain an authoritative setup transcript or a separately documented, provenance-labeled bootstrap from the original setup record. It must specify volume creation and population, mount points, user/permissions, network mode, fixed checkout and lock used, installation of hash-pinned StepFork runtime requirements, and environment-freeze capture. Do not invent missing commands or treat the author’s existing volume name as a reproducible setup. Until this gap is resolved, do not distribute this case as a turnkey replication package. The issue 2.35.0 / selected 3.13.0 provenance gate remains independently assessable and is not changed by this blocker.

## Cross-package consistency and final state

- The shared protocol and decision policy require independent source verification, bug reproduction, fix verification, an appropriate independent oracle, target-specific regression detection, raw evidence, environment records, and separate reporting of replay completion, trace fidelity, behavioral correctness, and regression detection.
- The tracking matrix agrees with the case READMEs: all four author statuses are **CONDITIONAL PASS**; no reviewer is assigned; every independent execution field is **NOT STARTED**; each final independent status is **PENDING**.
- Per-case reviewer forms use the decision policy's allowed statuses. A package-readiness label does not upgrade the experiment decision or assert independent validation.
- No reviewer identity or submission was created. No candidate experiment, production change, original raw-output change, commit, or push occurred during this audit.

**Overall:** the collection is not ready to send as four complete turnkey packages because the OpenAI Python setup blocker remains. SDK is ready with a separate verified integrity manifest; Agno and crewAI can be sent only with their disclosed reconstruction/provenance conditions.
