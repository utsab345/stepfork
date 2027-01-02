# Security Policy

## Supported versions

Only the latest release is supported. Stepfork is pre-1.0; alpha releases
receive fixes on the `main` branch and, when warranted, as patch releases.

## Reporting a vulnerability

Please report security issues privately so they can be fixed before a public
disclosure:

- Open a [GitHub Security Advisory][advisory] (preferred), or
- For issues that are not security-sensitive, open a regular
  [GitHub issue][issues].

Do not include real credentials, API keys, or live traces in a public issue.
If a report contains secrets, they will be redacted or the issue closed.

## What to include

- The Stepfork version (`stepfork --version`).
- The Python version and platform.
- A minimal `.sftrace` bundle or reproduction steps.
- The expected and actual behavior.

## Security model

Stepfork is local-first trace tooling. It does **not** provide encryption,
authenticated signatures, key management, or a general-purpose sandbox.

- **Trace data is never executed.** Stepfork imports only the trusted
  `MODULE:FUNCTION` entrypoint you name. Replay and export run your own code
  with your own privileges; they are not a sandbox.
- **Redaction is best-effort.** Known credential-shaped values are redacted at
  record time. Redaction can miss sensitive data. Inspect traces before
  sharing them.
- **Integrity is SHA-256 based and unkeyed.** `integrity.json` detects
  accidental modification, not malicious tampering. `replay` and `export` do
  not verify integrity by default; validate before trusting an untrusted
  bundle.
- **Untrusted bundles are untrusted input.** Treat `.sftrace` files from other
  people like any other untrusted data. See [docs/security.md](docs/security.md)
  for the full model and handling guidance.

## P0 Trusted-Local Scope

The P0 release candidate is scoped to trusted-local execution: trusted
runtime/trace/spec/workspace, trusted instrumented tools, a controlled
workspace, and no external workspace writers.

SUPPORTED:
Trusted-local execution under documented trusted runtime, trace, specification,
and controlled-workspace assumptions.

NOT GUARANTEED:
- Malicious-tool resistance.
- Untrusted trace authenticity.
- External-writer detection.
- Forged-evidence resistance.
- General filesystem write causality.

It does not claim general producer attribution, malicious-tool resistance,
trace authenticity, or filesystem write causality.

- Runtime artifact verification can reject ambiguous same-label producers
  without an event ID and fail closed for frozen/hybrid required artifacts
  without declared producer provenance.
- Tool-output write evidence, path binding, and last-writer checks are not
  filesystem causality proof; external/concurrent writers are outside the
  runtime lock and recorded invocation.
- `producer_event_id` is caller-supplied and authoritative when present; a
  decoy ID can pass if it names the named writer.
- Unkeyed SHA-256 integrity metadata is tamper-evident against accidental
  changes but is not cryptographic authentication and is not a runtime rejection
  for trace authenticity.

Residual findings: F2, F3, and F5 are general-scope release blockers; F1, F4,
and F6 are accepted limitations for the trusted-local scope. F7/F8 are
documented limitations. See `stepfork_p0_final_release_gate_report.md` and
`docs/security.md` for details and probe evidence.

[advisory]: https://github.com/utsab345/stepfork/security/advisories/new
[issues]: https://github.com/utsab345/stepfork/issues