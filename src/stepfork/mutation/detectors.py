"""Detector protocol and the evaluation-backed detector."""

from __future__ import annotations

from dataclasses import replace
from typing import Protocol

from stepfork.evaluation.api import evaluate_observation
from stepfork.evaluation.checks import CustomCheck
from stepfork.evaluation.models import EvaluationSpec
from stepfork.evaluation.observation import observation_from_trace
from stepfork.mutation.models import DetectionOutcome
from stepfork.trace import EvidenceManifest, Trace


class Detector(Protocol):
    """Something that decides whether a mutated run is rejected."""

    @property
    def name(self) -> str: ...

    def detect(
        self,
        trace: Trace,
        *,
        evidence: EvidenceManifest | None = None,
        evidence_error: str | None = None,
    ) -> DetectionOutcome: ...


class EvaluationDetector:
    """Detect mutations by evaluating the mutated observation against a spec."""

    def __init__(
        self,
        spec: EvaluationSpec,
        custom: dict[str, CustomCheck] | None = None,
    ) -> None:
        self.spec = spec
        self.custom = custom

    @property
    def name(self) -> str:
        return f"evaluation:{self.spec.name}"

    def detect(
        self,
        trace: Trace,
        *,
        evidence: EvidenceManifest | None = None,
        evidence_error: str | None = None,
    ) -> DetectionOutcome:
        try:
            observation = observation_from_trace(trace, evidence=evidence)
            if evidence_error is not None:
                observation = replace(observation, evidence_error=evidence_error)
            report = evaluate_observation(
                observation,
                self.spec,
                custom=self.custom,
            )
        except Exception as exc:
            return DetectionOutcome(error=f"{type(exc).__name__}: {exc}")
        return DetectionOutcome(report=report)
