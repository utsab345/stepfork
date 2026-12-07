"""Run a deterministic mutation campaign against an evaluation spec."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import replace
from pathlib import Path

from stepfork.evaluation.api import evaluate_observation
from stepfork.evaluation.checks import CustomCheck
from stepfork.evaluation.models import EvaluationSpec
from stepfork.evaluation.observation import observation_from_trace
from stepfork.mutation.detectors import Detector, EvaluationDetector
from stepfork.mutation.models import (
    MutationError,
    MutationKind,
    MutationReport,
    MutationResult,
    MutationStatus,
    summarize_results,
)
from stepfork.mutation.operators import (
    apply_evidence_mutation,
    apply_mutation,
    generate_mutations,
)
from stepfork.trace import EvidenceManifest, Trace, TraceStorageError
from stepfork.trace.evidence import read_and_validate_evidence_manifest


def run_mutation_campaign(
    path: str | Path,
    spec: EvaluationSpec,
    *,
    kinds: Iterable[MutationKind] | None = None,
    max_mutations: int = 50,
    custom: Mapping[str, CustomCheck] | None = None,
    detector: Detector | None = None,
) -> MutationReport:
    """Apply generated mutations and report which ones the spec rejects.

    The baseline trace must pass the spec first; otherwise a "killed" mutation
    would only re-observe an existing failure. Mutations that cannot be applied
    or evaluated are reported as ``invalid`` and excluded from the score.
    """
    if max_mutations < 1:
        raise MutationError("--max must be a positive integer")
    bundle = Path(path).expanduser()
    try:
        trace = Trace.load(bundle)
    except TraceStorageError as exc:
        raise MutationError(f"unable to read trace bundle: {exc}") from exc

    evidence: EvidenceManifest | None = None
    evidence_error: str | None = None
    try:
        evidence = read_and_validate_evidence_manifest(bundle, trace)
    except TraceStorageError as exc:
        evidence_error = str(exc)

    baseline_observation = observation_from_trace(trace, evidence=evidence)
    if evidence_error is not None:
        baseline_observation = replace(
            baseline_observation,
            evidence_error=evidence_error,
        )
    baseline = evaluate_observation(
        baseline_observation,
        spec,
        custom=dict(custom) if custom is not None else None,
    )
    if not baseline.passed:
        raise MutationError(
            "baseline trace does not pass the evaluation spec; fix the spec "
            "or baseline before measuring mutation detection"
        )

    active_detector: Detector = detector or EvaluationDetector(
        spec,
        dict(custom) if custom is not None else None,
    )
    mutations = generate_mutations(
        trace,
        evidence=evidence,
        kinds=kinds,
        limit=max_mutations,
    )

    results: list[MutationResult] = []
    for mutation in mutations:
        try:
            mutated_trace = apply_mutation(trace, mutation)
            mutated_evidence = apply_evidence_mutation(evidence, mutation)
        except Exception as exc:
            results.append(
                MutationResult(
                    mutation_id=mutation.mutation_id,
                    kind=mutation.kind,
                    description=mutation.description,
                    status=MutationStatus.INVALID,
                    error=f"{type(exc).__name__}: {exc}",
                )
            )
            continue

        outcome = active_detector.detect(
            mutated_trace,
            evidence=mutated_evidence,
            evidence_error=None if mutation.affects_evidence else evidence_error,
        )
        if outcome.invalid:
            results.append(
                MutationResult(
                    mutation_id=mutation.mutation_id,
                    kind=mutation.kind,
                    description=mutation.description,
                    status=MutationStatus.INVALID,
                    error=outcome.error or "detector produced no report",
                )
            )
            continue
        results.append(
            MutationResult(
                mutation_id=mutation.mutation_id,
                kind=mutation.kind,
                description=mutation.description,
                status=(
                    MutationStatus.KILLED if outcome.killed else MutationStatus.SURVIVED
                ),
                report=outcome.report,
            )
        )

    return summarize_results(
        source=str(bundle),
        spec_name=spec.name,
        baseline=baseline,
        results=results,
    )
