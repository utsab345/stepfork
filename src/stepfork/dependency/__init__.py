"""Experimental dependency-aware replay comparison.

This package is additive and opt-in. Strict replay and strict behavioral diff
remain the defaults; dependency-aware comparison only runs when explicitly
requested.
"""

from stepfork.dependency.compare import compare_traces_dependency_aware
from stepfork.dependency.graph import (
    DependencyGraph,
    IndependenceVerdict,
    build_dependency_graph,
)
from stepfork.dependency.metadata import (
    load_dependency_metadata,
    validate_dependency_metadata,
    write_dependency_metadata,
)
from stepfork.dependency.models import (
    CallIssue,
    ComparisonMode,
    ComparisonStatus,
    DependencyComparisonResult,
    DependencyEdge,
    DependencyEdgeReport,
    DependencyGraphError,
    DependencyMetadataError,
    DependencyProvenance,
    DependencyType,
    Independence,
    MatchedCallPair,
    ReorderedCall,
    RetryFinding,
    RetryInfo,
    SideEffectConflict,
    ToolEffect,
    TraceDependencyMetadata,
    reconcile_tool_effects,
)

__all__ = [
    "CallIssue",
    "ComparisonMode",
    "ComparisonStatus",
    "DependencyComparisonResult",
    "DependencyEdge",
    "DependencyEdgeReport",
    "DependencyGraph",
    "DependencyGraphError",
    "DependencyMetadataError",
    "DependencyProvenance",
    "DependencyType",
    "Independence",
    "IndependenceVerdict",
    "MatchedCallPair",
    "ReorderedCall",
    "RetryFinding",
    "RetryInfo",
    "SideEffectConflict",
    "ToolEffect",
    "TraceDependencyMetadata",
    "build_dependency_graph",
    "compare_traces_dependency_aware",
    "load_dependency_metadata",
    "reconcile_tool_effects",
    "validate_dependency_metadata",
    "write_dependency_metadata",
]
