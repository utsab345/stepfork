# Security Notes

Stepfork is local-first trace tooling. Its security features are designed
to reduce accidental leakage and make saved traces tamper-evident, not to prove
that a trace is safe to publish.

## Threat Model

Stepfork assumes traces are created and inspected locally by the developer. The
integrity record helps detect file changes after save when the expected record
is trusted.

Stepfork does not currently provide:

- authenticated signatures
- encryption
- key management
- sandboxing for untrusted code
- complete data-loss prevention

## P0 Trusted-Local Release Scope

The P0 release candidate is scoped to **trusted-local execution**, not general
adversarial execution.

SUPPORTED:
Trusted-local execution under documented trusted runtime, trace, specification,
and controlled-workspace assumptions.

NOT GUARANTEED:
- Malicious-tool resistance.
- Untrusted trace authenticity.
- External-writer detection.
- Forged-evidence resistance.
- General filesystem write causality.

### Supported scope

- Trusted runtime and trusted trace generation/specifications.
- Trusted artifact specifications and independently supplied expected values.
- Controlled workspace with no malicious tools or external workspace writers.
- No untrusted/rewritten traces and no caller-supplied attribution that names
  a different invocation than the intended producer.
- Shared-workspace runs serialized; isolated workspaces for parallelism.

In this scope, Stepfork can reject ambiguous same-label producers without an
event ID, fail closed for frozen/hybrid required artifacts without declared
producer provenance, and provide the V1-V5 default-config safeguards documented
elsewhere.

### Unsupported scope

- Malicious tools that forge write evidence or perform external writes.
- Untrusted or rewritten traces, including consistent ID/run-ID mutations.
- External workspace mutation or concurrent writers outside Stepfork.
- Caller-supplied `producer_event_id` values that name a decoy or a different
  invocation than intended.
- General filesystem write causality, trace authenticity, or malicious-tool
  resistance.

In this scope, Stepfork does **not** prove that the declared producer actually
performed the final write. Tool-output write evidence, final-content comparison,
and recorded invocation ordering are not filesystem causality proof. External
writers are outside the runtime lock and recorded invocation. Unkeyed integrity
metadata is not cryptographic authentication. See
`stepfork_producer_attribution_independent_review.md` and
`stepfork_p0_final_release_gate_report.md` for probe evidence and the final
release-gate classification.

### Residual findings F1-F6

| ID | Finding | Classification | Release status |
|---|---|---|---|
| F1 | Cleanup descriptor leak (one per declared target per cleanup, including repeated missing-path cleanup) | Accepted limitation | Not a release blocker for trusted-local scope; mitigate/close before a long-running reliability claim |
| F2 | Unbounded FIFO/device blocking during verification | Release blocker for general/untrusted workspace (availability DoS); accepted limitation for controlled workspace | General-scope release blocker |
| F3 | Verification TOCTOU after symlink resolution can read/replace content between validation and final read | Release blocker for external-mutation scope (false attribution/security); accepted limitation for controlled workspace | General-scope release blocker |
| F4 | Cleanup can act on a replaced parent after preflight and miss the current target | Accepted limitation | Not a release blocker; runtime fails closed with no material change |
| F5 | Backup/crash/unlink data loss or recoverable hidden backups; repeated cleanup does not auto-recover | Release blocker for general data-loss/recoverability; accepted limitation for supported scope with documented manual recovery | General-scope release blocker |
| F6 | Direct cleanup/verification APIs bypass the runtime workspace lock | Accepted limitation (direct-API design boundary; runtime path locked) | Not a runtime release blocker; document or lock direct APIs |

F7 (lock timeout/serialization) and F8 (comparator third-field/NFD false
negatives) are documented limitations outside F1-F6.

## Handling Untrusted Bundles

A `.sftrace` bundle is a directory of JSON files you may receive from someone
else. Treat it like any other untrusted input:

- **Traces are not executed.** Stepfork imports only the `MODULE:FUNCTION`
  entrypoint you name. It never imports or runs code embedded in a bundle.
- **Symlinks are followed.** Payload files inside a bundle are opened by
  name, so a hostile bundle could point `events.jsonl` at any readable file.
  The target must still parse as valid trace JSON, and Stepfork never executes
  it, so the exposure is bounded, but inspect a bundle's file types before
  replaying or exporting with it.
- **Payloads are loaded into memory.** Stepfork reads whole payload files.
  Oversized bundles can consume memory; keep shared bundles small.
- **Redaction happens at record time, not load time.** A bundle created by an
  older tool, or hand-edited, may contain values redaction would remove today.
  Use `stepfork inspect --events` to review payloads before sharing them.

## Integrity

New bundles include `integrity.json` with SHA-256 digests for the three payload
files. SHA-256 is not encryption. The integrity file is not a digital signature.
An attacker who can modify both the trace files and `integrity.json` can
recompute the record.

Integrity statuses:

- `verified`: recorded digests match current files
- `mismatch`: at least one digest or payload hash does not match
- `unverified_legacy`: no integrity metadata is present

Integrity is verified on demand. `stepfork validate --verify-integrity` and
`stepfork inspect` check it; `stepfork replay` and `stepfork export` do not by
default, so use `validate --verify-integrity` before relying on a bundle from
an untrusted source. Runtime artifact verification and producer attribution do
not verify trace integrity by default. This record is **unkeyed integrity
metadata**: it is not cryptographic authentication and must not be described as
a signature or as proof of origin. An attacker with write access can modify the
bundle and recompute the record; a runtime check would still need a trusted
signature/anchor or external audit log to bind the trace to a trusted
execution.

## Trace Data Is Not Code

Trace bundles are treated strictly as data. Stepfork never executes code,
imports modules, or evaluates expressions found in a trace. Replay and export
import only the trusted `MODULE:FUNCTION` entrypoint you name on the command
line. Generated pytest tests come from a fixed, reviewed template; trace payloads
become sanitized JSON literals and are never interpolated into executable code.
No `eval` or `exec` is used on trace data.

Running an entrypoint under replay still executes your own code with your own
privileges. Replay is not a sandbox.

## Redaction

On save, Stepfork recursively redacts known sensitive keys and common
credential-looking strings before persistence and before payload hashes are
computed. Examples include `api_key`, `authorization`, `password`, bearer
tokens, GitHub token shapes, and common `sk-...` API-key-like strings.

This is best effort. It can miss sensitive data in unusual tool outputs,
domain-specific identifiers, free-form model text, screenshots, binary blobs, or
provider-specific credential formats that are not recognized yet.

Inspect traces before sharing them.

## Safe Sharing Practices

- Prefer sharing small, synthetic traces you have reviewed.
- Run `stepfork validate --verify-integrity` before relying on a fixture.
- Run `stepfork inspect` and review payloads before sending a bundle anywhere.
- Treat legacy bundles as unverified unless independently trusted.
