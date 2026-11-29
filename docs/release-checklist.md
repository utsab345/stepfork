# Release Checklist

This checklist applies to publishing Stepfork publicly. The current version is
tracked as a single source of truth in `src/stepfork/version.py` and read by
hatchling via `[tool.hatch.version]`.

## Before the release

- [ ] `git status` is clean on `main`.
- [ ] `uv run ruff check .` passes.
- [ ] `uv run ruff format --check .` passes.
- [ ] `uv run mypy` passes.
- [ ] `uv run pytest` passes.
- [ ] `uv run pytest --cov=stepfork --cov-branch --cov-report=term-missing`
      is at or above the documented coverage target.
- [ ] `uv run mkdocs build --strict` passes.
- [ ] `uv build` produces `dist/stepfork-<version>-py3-none-any.whl` and a
      `.tar.gz` with the expected version.
- [ ] `uvx twine check dist/*` passes for both artifacts.
- [ ] Fresh-install smoke: in a clean virtualenv, install the wheel plus
      `pytest` and the optional extras under test, then run all demos and
      check the CLI:
      ```bash
      pip install "stepfork[openai,langgraph]"
      python examples/quickstart/demo.py
      python examples/booking_agent/demo.py
      python examples/refund_agent/demo.py
      python examples/openai_chat/demo.py
      python examples/langgraph_agent/demo.py
      python examples/model_decision/demo.py
      stepfork --version
      ```
- [ ] `CHANGELOG.md` has an entry for the new version.
- [ ] `docs/` reflects current behavior (recording, replay, diff, pytest
      export, trace format, security, development).
- [ ] All bundled end-to-end examples run to completion (`rc 0`).
- [ ] `git diff --check` reports no whitespace errors.
- [ ] The GitHub repo description and topics are current, and the README's
      release-facing feature status matches reality.

## Publishing

Public releases use the committed GitHub Actions trusted-publishing workflow.
Creating the GitHub Release triggers `publish.yml`, which publishes via OIDC
without a stored token. Do not use `uv publish` for a public release. See the
[PyPI publishing checklist](pypi-publishing.md) for the trusted-publishing
procedure and verification steps.

- [ ] Decide the `Development Status` classifier, bump
      `src/stepfork/version.py`, and record the rationale in the release notes.
- [ ] Commit the version bump and changelog; tag with `git tag v<version>`
      (only when explicitly approved).
- [ ] Create a GitHub Release with the built artifacts and only the current
      section of `CHANGELOG.md` (only when explicitly approved):
      ```bash
      python3 - <<'PY' > /tmp/stepfork-release-notes.md
      from pathlib import Path

      text = Path("CHANGELOG.md").read_text(encoding="utf-8")
      start = text.index("## [0.3.0]")
      end = text.find("\n## [", start + 1)
      print(text[start:end if end != -1 else None].strip())
      PY
      gh release create v<version> dist/stepfork-<version>*.whl dist/stepfork-<version>*.tar.gz \
        --title "Stepfork v<version>" --notes-file /tmp/stepfork-release-notes.md
      ```
- [ ] Confirm the `publish.yml` run succeeds and the artifacts appear on PyPI.

## After the release

- [ ] Re-run the full gate once on the tagged commit.
- [ ] Confirm the release page shows the wheel and sdist assets.
- [ ] Update this checklist with anything that tripped you up.
