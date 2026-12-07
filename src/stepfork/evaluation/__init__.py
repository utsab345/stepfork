"""Deterministic, composable evaluation for agent traces and replays."""

from stepfork.evaluation.api import (
    evaluate_bundle,
    evaluate_observation,
    evaluate_replay,
)
from stepfork.evaluation.checks import (
    CustomCheck,
    CustomEvaluator,
    EvaluationSuite,
    Evaluator,
    build_evaluators,
)
from stepfork.evaluation.models import (
    ArgumentExpectation,
    CheckResult,
    CheckStatus,
    CustomEvaluatorRef,
    ErrorExpectation,
    EvaluationError,
    EvaluationReport,
    EvaluationSpec,
    ObservationSummary,
    OutputExpectation,
    RetrievalExpectation,
    ToolOutputExpectation,
    TrajectoryExpectation,
    load_evaluation_spec,
)
from stepfork.evaluation.observation import (
    Observation,
    ObservedCall,
    ObservedRetrieval,
    observation_from_replay,
    observation_from_trace,
)

__all__ = [
    "ArgumentExpectation",
    "CheckResult",
    "CheckStatus",
    "CustomCheck",
    "CustomEvaluator",
    "CustomEvaluatorRef",
    "ErrorExpectation",
    "EvaluationError",
    "EvaluationReport",
    "EvaluationSpec",
    "EvaluationSuite",
    "Evaluator",
    "Observation",
    "ObservationSummary",
    "ObservedCall",
    "ObservedRetrieval",
    "OutputExpectation",
    "RetrievalExpectation",
    "ToolOutputExpectation",
    "TrajectoryExpectation",
    "build_evaluators",
    "evaluate_bundle",
    "evaluate_observation",
    "evaluate_replay",
    "load_evaluation_spec",
    "observation_from_replay",
    "observation_from_trace",
]
