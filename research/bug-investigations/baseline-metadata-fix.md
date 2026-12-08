# Named Baseline Metadata Persistence Fix

## Change

`src/stepfork/baseline/manager.py` now copies each recognized optional
integrity sidecar (`evidence.json` and/or `fork.json`) when it is present in a
valid source bundle. Bundle validation continues to require the required trace
files and `integrity.json`; present optional sidecars also receive the
baseline manager's regular-file and symlink checks. The copied bundle is
revalidated with the original integrity record. Integrity validation was not
weakened, metadata is not dropped, and the package version was not changed.

`tests/unit/test_baseline.py` now parameterizes plain, evidence-only, fork-only,
and combined bundles. The tests verify save/load, bundle and integrity
validation, metadata readability, byte-for-byte optional sidecar preservation,
and that saving does not change any source bundle file.

`docs/baselines.md` now documents preservation of recognized optional sidecars.

The original investigation (`baseline-metadata.md`) and reproducer
(`reproduce_baseline_metadata.py`) were preserved unchanged.

## Local verification

All results below were run in the current repository workspace. They are
local verification, not independent review.

| Command | Result |
| --- | --- |
| `uv run pytest -q tests/unit/test_baseline.py` | Passed: 23 tests. |
| `uv run pytest -q` | Passed: 883 tests. |
| `uv run ruff check . && uv run ruff format --check .` | Passed; 504 files already formatted. |
| `uv run mypy src/stepfork` | Passed; no issues in 84 source files. |
| `uv run mkdocs build --strict --site-dir /tmp/stepfork-baseline-docs-check-20261208` | Passed; documentation built in 1.13 seconds. The command ran with a temporary output directory and removed it afterward. |
| `uv run python research/bug-investigations/reproduce_baseline_metadata.py` | Exited 1 at the evidence-only case with `AssertionError: evidence-only unexpectedly saved without its sidecars`. This is the original bug reproducer asserting the old failure; its assertion now fails because saving succeeds. It was intentionally not edited. |

The full test suite's parameterized cases establish that all four source
bundle shapes save, load, and revalidate successfully. Each case also compares
source file bytes before and after the save. The preserved standalone
reproducer stops at evidence-only after detecting the fix; the remaining
sidecar combinations are exercised by the regression tests.

## Independent verification

No verification by John is claimed or recorded here. Independent verification
remains separate from these local test, lint, type-check, and documentation
results.

## Changed files

- `src/stepfork/baseline/manager.py`
- `tests/unit/test_baseline.py`
- `docs/baselines.md`
- `research/bug-investigations/baseline-metadata-fix.md` (this record)

No commit or push was made.
