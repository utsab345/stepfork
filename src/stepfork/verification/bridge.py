"""Bridge between artifact verification and the evaluation custom-check API.

Imported lazily by ``stepfork.verification`` so the core artifact module stays
free of evaluation dependencies.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from stepfork.evaluation.checks import CustomCheck
from stepfork.evaluation.models import CheckResult, CheckStatus
from stepfork.verification.artifact import (
    ArtifactComparator,
    ArtifactSpec,
    ExecutionContext,
    VerificationReport,
    verify_artifacts,
)


def make_artifact_check(
    specs: tuple[ArtifactSpec, ...],
    *,
    expected_by_name: dict[str, object],
    context: ExecutionContext,
    comparator: ArtifactComparator | None = None,
    workspace: str | Path | None = None,
    clean_workspace: bool = False,
) -> Callable[[object], CheckResult | bool]:
    """Build a :class:`stepfork.evaluation.checks.CustomCheck` from artifact specs.

    The returned callable accepts an
    :class:`stepfork.evaluation.observation.Observation` (unused for the
    verdict; the verdict comes from filesystem inspection) and returns a single
    :class:`CheckResult` whose status is one of PASSED, FAILED, NOT_EVALUATED,
    or ERROR.
    """

    comparator = comparator or ArtifactComparator()

    def _check(observation: object) -> CheckResult:
        try:
            report: VerificationReport = verify_artifacts(
                specs,
                expected_by_name=expected_by_name,
                context=context,
                comparator=comparator,
                workspace=workspace,
                clean_workspace=clean_workspace,
            )
        except Exception as exc:  # noqa: BLE001 - surface as ERROR, never success
            return CheckResult(
                name="artifact.verification",
                kind="artifact",
                status=CheckStatus.ERROR,
                message=f"{type(exc).__name__}: {exc}",
            )
        results = report.artifacts
        if not results:
            return CheckResult(
                name="artifact.verification",
                kind="artifact",
                status=CheckStatus.NOT_EVALUATED,
                message="no artifact specs configured",
            )
        overall = report.overall
        status_map = {
            "PASSED": CheckStatus.PASSED,
            "FAILED": CheckStatus.FAILED,
            "NOT_EVALUATED": CheckStatus.NOT_EVALUATED,
            "ERROR": CheckStatus.ERROR,
        }
        status = status_map[overall]
        details = {
            r.name: {"verdict": r.verdict, "detail": r.detail, "path": r.path}
            for r in results
        }
        if overall == "NOT_EVALUATED":
            message = "; ".join(r.detail or r.name for r in results) or "not evaluated"
        elif overall == "PASSED":
            message = "all artifacts verified"
        elif overall == "FAILED":
            message = "; ".join(
                f"{r.name}: {r.detail}" for r in results if r.verdict == "FAILED"
            )
        else:
            message = "; ".join(
                f"{r.name}: {r.detail}" for r in results if r.verdict == "ERROR"
            )
        return CheckResult(
            name="artifact.verification",
            kind="artifact",
            status=status,
            message=message,
            details=details,
        )

    return _check