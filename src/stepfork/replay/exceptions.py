"""Structured exceptions raised while replaying a recorded trace."""

from __future__ import annotations


class ReplayError(Exception):
    """Base class for every replay failure."""


class ReplayMismatchError(ReplayError):
    """The live execution diverged from the recorded dependency sequence."""

    def __init__(self, message: str = "", *, index: int | None = None):
        self.index = index
        super().__init__(message)


class ReplayExhaustedError(ReplayMismatchError):
    """A dependency call was made after every recorded call was consumed."""


class ReplayDependencyError(ReplayMismatchError):
    """Dependency-aware replay cannot safely consume the current call.

    The live call may still match a recorded call, but reordering it would
    violate a declared dependency or an ordering whose safety cannot be
    established.
    """


class ReplayPolicyError(ReplayError):
    """A replay policy forbids handling the dependency call automatically."""


class RecordedDependencyError(ReplayError):
    """Replay reproduced a dependency failure captured in the trace.

    The original exception type cannot be reconstructed safely, so replay
    raises this dedicated exception carrying the recorded error type and
    sanitized message.
    """

    def __init__(self, *, kind: str, name: str, error_type: str, message: str):
        self.kind = kind
        self.name = name
        self.error_type = error_type
        self.message = message
        super().__init__(
            f"recorded {kind} failure for {name!r}: {error_type}: {message}"
        )
