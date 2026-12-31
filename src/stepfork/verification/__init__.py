"""Independent post-execution artifact verification.

This package is opt-in and does not alter recording, replay, or trace behavior.
Artifact materialization is determined by inspecting actual files on disk, never
by replay mode or by :class:`stepfork.replay.session.ExecutedCall.action` -- an
instrumented tool may be substituted while an uninstrumented write still
materializes a file, and vice versa.
"""

from stepfork.verification.artifact import (
    ArtifactComparator,
    ArtifactResult,
    ArtifactSpec,
    ExecutionContext,
    VerificationReport,
    Verdict,
    verify_artifacts,
)

# Bridge is imported lazily-ish: it pulls in evaluation, so import it after the
# core artifact module is fully defined.
from stepfork.verification.bridge import make_artifact_check

__all__ = [
    "ArtifactComparator",
    "ArtifactResult",
    "ArtifactSpec",
    "ExecutionContext",
    "VerificationReport",
    "Verdict",
    "make_artifact_check",
    "verify_artifacts",
]
