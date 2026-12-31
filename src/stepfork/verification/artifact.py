"""Core artifact verification primitives.

Verifies that files produced by (or expected from) an agent execution match an
independent expectation. Materialization is established by inspecting the
filesystem after execution, never inferred from trace success or replay action.

The module is dependency-light: only the standard library plus
``stepfork.evaluation.models`` (for the custom-check bridge) and
``stepfork.trace`` types for JSON typing.
"""

from __future__ import annotations

import io
import os
import sqlite3
import zipfile
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Literal

from stepfork.trace.models import JsonValue

Verdict = Literal["PASSED", "FAILED", "NOT_EVALUATED", "ERROR"]
ArtifactCompareFn = Callable[["ArtifactSpec", str | Path, object], "ArtifactResult"]


@dataclass(frozen=True)
class ArtifactSpec:
    """Declaration of one expected artifact.

    Expected values come from a trusted test fixture, never from the agent or
    the trace. ``path`` is resolved relative to the verification workspace and
    must not escape it (see :func:`verify_artifacts`).
    """

    name: str
    path: str
    kind: str = "apkg"  # "apkg" | "json" | "bytes" | "text"
    required: bool = True


@dataclass(frozen=True)
class ExecutionContext:
    """Explicit execution/materialization context.

    Supplied by the caller; never inferred from trace success or from
    ``ExecutedCall.action``.

    Parameters:
        mode: "normal" | "live" | "replay" -- how the run was executed.
        materialized: whether artifacts are expected to be materialized in this
            execution. ``False`` for replay-only/substituted execution, where
            artifacts are intentionally not produced by instrumented tools.
        call_action: advisory only -- the replay ``action`` for the
            artifact-producing call ("substituted" | "executed"). Not
            determinative of the verdict.
    """

    mode: str
    materialized: bool
    call_action: str | None = None


@dataclass(frozen=True)
class ArtifactResult:
    name: str
    path: str
    verdict: Verdict
    detail: str
    expected: object = None
    actual: object = None


@dataclass(frozen=True)
class VerificationReport:
    overall: Verdict
    artifacts: tuple[ArtifactResult, ...]


class ArtifactComparator:
    """Byte-independent comparator, dispatched by ``spec.kind``.

    Built-in ``apkg`` comparator: parse the ZIP's ``collection.anki2`` SQLite,
    emit canonical ``(question, answer)`` pairs, compare with
    ``collections.Counter`` semantics. Multiplicity catches duplicate cards;
    order, timestamps, and GUIDs are ignored.

    Pass a custom ``fn`` to handle additional kinds:
    ``ArtifactComparator(fn=my_compare)``.
    """

    def __init__(self, fn: ArtifactCompareFn | None = None) -> None:
        self._fn = fn

    def __call__(
        self, spec: ArtifactSpec, path: str | Path, expected: object
    ) -> ArtifactResult:
        fn = self._fn or _COMPARATORS.get(spec.kind)
        if fn is None:
            raise NotImplementedError(f"no comparator registered for kind={spec.kind!r}")
        return fn(spec, path, expected)


# ---------------------------------------------------------------------------
# Comparators
# ---------------------------------------------------------------------------

def _counter_compare(
    actual: list[tuple[str, str]], expected: list[tuple[str, str]]
) -> tuple[bool, dict]:
    actual_counter = Counter(actual)
    expected_counter = Counter(expected)
    passed = actual_counter == expected_counter
    detail = {
        "expected": dict(expected_counter),
        "actual": dict(actual_counter),
        "missing": dict(expected_counter - actual_counter),
        "extra": dict(actual_counter - expected_counter),
    }
    return passed, detail


def _parse_apkg_pairs(path: Path) -> list[tuple[str, str]]:
    """Parse canonical (question, answer) pairs from a minimal .apkg archive."""
    field_sep = "\x1f"
    sqlite_name = "collection.anki2"
    with zipfile.ZipFile(path) as zf:
        if sqlite_name not in zf.namelist():
            raise ValueError(f"missing {sqlite_name}")
        blob = zf.read(sqlite_name)
    con = sqlite3.connect(":memory:")
    try:
        con.executescript(blob.decode("utf-8"))
        rows = con.execute("SELECT flds FROM notes ORDER BY id").fetchall()
    except sqlite3.OperationalError as exc:
        raise ValueError(f"no notes table: {exc}") from exc
    finally:
        con.close()
    pairs: list[tuple[str, str]] = []
    for (flds,) in rows:
        fields = flds.split(field_sep)
        if len(fields) >= 2:
            pairs.append((fields[0], fields[1]))
    return pairs


def _apkg_compare(spec: ArtifactSpec, path: str | Path, expected: object) -> ArtifactResult:
    path = Path(path)
    if not path.exists():
        return ArtifactResult(
            name=spec.name,
            path=str(path),
            verdict="FAILED",
            detail="artifact missing",
            expected=expected,
            actual=[],
        )
    try:
        actual_pairs = _parse_apkg_pairs(path)
    except Exception as exc:  # noqa: BLE001 - surface parse errors as ERROR
        return ArtifactResult(
            name=spec.name,
            path=str(path),
            verdict="ERROR",
            detail=f"parse error: {exc}",
            expected=expected,
            actual=None,
        )
    passed, detail = _counter_compare(actual_pairs, expected or [])
    return ArtifactResult(
        name=spec.name,
        path=str(path),
        verdict="PASSED" if passed else "FAILED",
        detail=("pairs match" if passed else f"pair mismatch: {detail}"),
        expected=expected,
        actual=actual_pairs,
    )


_COMPARATORS: dict[str, ArtifactCompareFn] = {
    "apkg": _apkg_compare,
}


# ---------------------------------------------------------------------------
# Workspace / path security
# ---------------------------------------------------------------------------

def _resolve_within_workspace(
    workspace: Path | None, rel_path: str
) -> Path:
    """Resolve ``rel_path`` within ``workspace`` and reject escapes.

    Rejects absolute paths, ``..`` traversal, and symlinks that resolve outside
    the workspace.
    """
    if os.path.isabs(rel_path):
        raise ValueError(f"artifact path must be relative to workspace: {rel_path!r}")
    parts = Path(rel_path).parts
    if ".." in parts:
        raise ValueError(f"artifact path must not traverse parents: {rel_path!r}")

    base = (workspace or Path.cwd()).resolve()
    resolved = (base / rel_path).resolve()

    if hasattr(resolved, "is_relative_to"):
        if not resolved.is_relative_to(base):
            raise ValueError(f"artifact path escapes workspace: {rel_path!r}")
    else:  # pragma: no cover - Python < 3.9 fallback
        if not (
            str(resolved) == str(base)
            or str(resolved).startswith(str(base) + os.sep)
        ):
            raise ValueError(f"artifact path escapes workspace: {rel_path!r}")

    return resolved
def _overall(results: tuple[ArtifactResult, ...]) -> Verdict:
    if any(r.verdict == "ERROR" for r in results):
        return "ERROR"
    if any(r.verdict == "FAILED" for r in results):
        return "FAILED"
    if any(r.verdict == "NOT_EVALUATED" for r in results):
        return "NOT_EVALUATED"
    return "PASSED"


def _verify_one(
    spec: ArtifactSpec,
    expected: object,
    comparator: ArtifactComparator,
    resolved_path: Path,
) -> ArtifactResult:
    if spec.required:
        return comparator(spec, resolved_path, expected)
    # Optional artifact: absent is NOT_EVALUATED, present is compared.
    if not resolved_path.exists():
        return ArtifactResult(
            name=spec.name,
            path=str(spec.path),
            verdict="NOT_EVALUATED",
            detail="optional artifact absent",
            expected=expected,
        )
    return comparator(spec, resolved_path, expected)


def verify_artifacts(
    specs: tuple[ArtifactSpec, ...],
    *,
    expected_by_name: dict[str, object],
    context: ExecutionContext,
    comparator: ArtifactComparator | None = None,
    workspace: str | Path | None = None,
    clean_workspace: bool = False,
) -> VerificationReport:
    """Verify artifacts after execution.

    Args:
        specs: declared expected artifacts (from a trusted fixture).
        expected_by_name: independent expected values per artifact name, never
            supplied by the agent or the trace.
        context: explicit execution/materialization context.
        comparator: byte-independent comparator (defaults to built-in kinds).
        workspace: directory constraining artifact paths (default cwd).
        clean_workspace: remove declared artifact paths before inspection so a
            stale/pre-existing artifact cannot silently satisfy a new
            expectation. Opt-in; destructive.

    Verdict rules (fail-closed):
      - No specs configured        -> NOT_EVALUATED
      - context.materialized=False (replay-only) -> NOT_EVALUATED
          (cannot attribute any existing file to the instrumented export)
      - context.materialized=True:
          missing/invalid required artifact -> FAILED
          present + match -> PASSED
          parse/inspect error -> ERROR
    """
    comparator = comparator or ArtifactComparator()

    if not specs:
        return VerificationReport(overall="NOT_EVALUATED", artifacts=())

    base = (Path(workspace) if workspace is not None else Path.cwd()).resolve()

    # Validate every declared path upfront: reject absolute paths, parent
    # traversal, and symlinks that resolve outside the workspace. Fail fast
    # rather than attempting verification on an escaping path.
    resolved: dict[str, Path] = {}
    for spec in specs:
        resolved[spec.name] = _resolve_within_workspace(base, spec.path)

    # Clean-workspace baseline: remove declared artifacts before inspection so
    # a stale/pre-existing file cannot satisfy a fresh expectation. Opt-in;
    # destructive.
    if clean_workspace:
        for spec in specs:
            target = resolved[spec.name]
            if target.exists() or target.is_symlink():
                target.unlink(missing_ok=True)

    if not context.materialized:
        return VerificationReport(
            overall="NOT_EVALUATED",
            artifacts=tuple(
                ArtifactResult(
                    name=s.name,
                    path=str(s.path),
                    verdict="NOT_EVALUATED",
                    detail="replay-only: artifact not materialized by instrumented tool",
                    expected=expected_by_name.get(s.name),
                )
                for s in specs
            ),
        )

    results = tuple(
        _verify_one(s, expected_by_name.get(s.name), comparator, resolved[s.name])
        for s in specs
    )
    return VerificationReport(overall=_overall(results), artifacts=results)
