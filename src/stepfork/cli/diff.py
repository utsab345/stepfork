"""`stepfork diff` command."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Annotated, Any

import typer
from rich.console import Console

from stepfork.dependency import (
    ComparisonMode,
    ComparisonStatus,
    DependencyComparisonResult,
    DependencyMetadataError,
    compare_traces_dependency_aware,
)
from stepfork.diff import DiffResult, FieldChange, StepDiff, diff_traces
from stepfork.trace import TraceStorageError
from stepfork.trace.redaction import redact_json

console = Console()
VALUE_LIMIT = 120

RESULT_EQUIVALENT = "BEHAVIOR EQUIVALENT"
RESULT_CHANGED = "BEHAVIOR CHANGED"


def diff_command(
    baseline: Annotated[
        Path,
        typer.Argument(
            help="Baseline .sftrace directory bundle.",
            exists=False,
            file_okay=False,
            dir_okay=True,
        ),
    ],
    candidate: Annotated[
        Path,
        typer.Argument(
            help="Candidate .sftrace directory bundle.",
            exists=False,
            file_okay=False,
            dir_okay=True,
        ),
    ],
    json_output: Annotated[
        bool,
        typer.Option("--json", help="Emit machine-readable JSON (no Rich markup)."),
    ] = False,
    comparison: Annotated[
        ComparisonMode,
        typer.Option(
            "--comparison",
            help=(
                "Comparison strategy. 'strict' preserves recorded call order; "
                "'dependency-aware' is experimental and allows reordering only "
                "when declared tool effects establish independence."
            ),
            case_sensitive=False,
        ),
    ] = ComparisonMode.STRICT,
    allow_unverified_dependency_metadata: Annotated[
        bool,
        typer.Option(
            "--allow-unverified-dependency-metadata",
            help=(
                "Accept dependencies.json from a trusted legacy bundle without "
                "integrity verification. Do not use for untrusted traces."
            ),
        ),
    ] = False,
) -> None:
    """Compare the behavior of two recorded agent runs.

    Exit codes: 0 behavior equivalent, 1 meaningful behavioral difference or
    an uncertain dependency-aware comparison, 2 invalid or unreadable input.
    """
    if comparison is ComparisonMode.DEPENDENCY_AWARE:
        _run_dependency_aware(
            baseline,
            candidate,
            json_output=json_output,
            allow_unverified_dependency_metadata=(
                allow_unverified_dependency_metadata
            ),
        )
        return

    try:
        result = diff_traces(baseline, candidate)
    except (TraceStorageError, OSError) as exc:
        if json_output:
            _write_json(
                {
                    "error": "unreadable_trace",
                    "message": _sanitize_text(str(exc)),
                }
            )
        else:
            console.print("[red]Unable to compare traces.[/red]")
            console.print(_sanitize_text(str(exc)))
        raise typer.Exit(2) from exc

    if json_output:
        sys.stdout.write(result.model_dump_json())
        sys.stdout.write("\n")
        raise typer.Exit(0 if result.equivalent else 1)

    print_diff(result)
    raise typer.Exit(0 if result.equivalent else 1)


def _run_dependency_aware(
    baseline: Path,
    candidate: Path,
    *,
    json_output: bool,
    allow_unverified_dependency_metadata: bool,
) -> None:
    try:
        result = compare_traces_dependency_aware(
            baseline,
            candidate,
            allow_unverified_dependency_metadata=(
                allow_unverified_dependency_metadata
            ),
        )
    except (TraceStorageError, DependencyMetadataError, OSError) as exc:
        message = _sanitize_text(str(exc))
        if json_output:
            _write_json({"error": "invalid_dependency_comparison", "message": message})
        else:
            console.print("[red]Unable to run dependency-aware comparison.[/red]")
            console.print(message)
        raise typer.Exit(2) from exc

    if json_output:
        sys.stdout.write(result.model_dump_json())
        sys.stdout.write("\n")
        raise typer.Exit(0 if result.status is ComparisonStatus.PASSED else 1)

    print_dependency_diff(result)
    raise typer.Exit(0 if result.status is ComparisonStatus.PASSED else 1)


def print_dependency_diff(result: DependencyComparisonResult) -> None:
    console.print(
        "[bold]Stepfork Dependency-Aware Diff[/bold] [dim](experimental)[/dim]"
    )
    console.print()
    console.print(f"Baseline:  {result.baseline_calls} recorded call(s)")
    console.print(f"Candidate: {result.candidate_calls} recorded call(s)")
    console.print(f"Matched:   {len(result.matched)} call(s)")
    console.print()

    for call in result.reordered:
        verdict = "allowed" if call.allowed else "blocked"
        colour = "green" if call.allowed else "red"
        console.print(
            f"[{colour}]~[/{colour}] {call.label} "
            f"({verdict}: {_sanitize_text(call.reason)})"
        )

    edge_count = len(result.validated_edges)
    if result.violated_edges or result.unresolved_edges or edge_count:
        console.print()
        console.print(
            f"Dependency edges: {edge_count} validated, "
            f"{len(result.violated_edges)} violated, "
            f"{len(result.unresolved_edges)} unresolved"
        )

    for issue in [
        *result.missing_calls,
        *result.unexpected_calls,
        *result.duplicate_calls,
        *result.changed_calls,
    ]:
        console.print(f"[red]FAIL[/red] {_sanitize_text(issue.message)}")

    for finding in result.retry_findings:
        verdict = "allowed" if finding.allowed else "rejected"
        console.print(
            f"Retry {finding.label}: {verdict} ({_sanitize_text(finding.reason)})"
        )

    if result.unknown_effects:
        console.print()
        console.print(
            "Unknown effects: " + ", ".join(result.unknown_effects)
        )

    diagnostics = result.format_diagnostics()
    if diagnostics:
        console.print()
        console.print(diagnostics)

    console.print()
    colour = {
        ComparisonStatus.PASSED: "green",
        ComparisonStatus.FAILED: "red",
        ComparisonStatus.UNCERTAIN: "yellow",
    }[result.status]
    console.print(f"[{colour}]Result: {result.status.value.upper()}[/{colour}]")


def print_diff(result: DiffResult) -> None:
    console.print("[bold]Stepfork Behavioral Diff[/bold]")
    console.print()
    console.print(f"Baseline:  {result.baseline.path or '(in-memory trace)'}")
    console.print(f"Candidate: {result.candidate.path or '(in-memory trace)'}")
    console.print()

    for step in result.steps:
        _print_step(step)

    if not result.equivalent:
        console.print(
            f"Steps: {len(result.steps)} total "
            f"({result.changed} changed, {result.added} added, "
            f"{result.removed} removed, {result.reordered} reordered, "
            f"{result.unchanged} unchanged)"
        )
        if result.first_divergence_index is not None:
            console.print(
                f"Earliest divergence: step {result.first_divergence_index + 1}"
            )
        console.print()
        console.print(f"[red]Result: {RESULT_CHANGED}[/red]")
    else:
        console.print(f"Steps: {len(result.steps)} total (all unchanged)")
        console.print()
        console.print(f"[green]Result: {RESULT_EQUIVALENT}[/green]")


def _print_step(step: StepDiff) -> None:
    header = f"{step.step_type}: {step.label}"
    if step.kind == "added":
        console.print(f"[green]+[/green] {header} [green](added)[/green]")
        if step.explanation:
            console.print(f"  why: {step.explanation}")
        return
    if step.kind == "removed":
        console.print(f"[red]-[/red] {header} [red](removed)[/red]")
        if step.explanation:
            console.print(f"  why: {step.explanation}")
        return
    if step.kind == "reordered":
        console.print(f"[yellow]~[/yellow] {header} [yellow](reordered)[/yellow]")
        if step.explanation:
            console.print(f"  why: {step.explanation}")
        return

    console.print(header)
    if not step.changes:
        console.print("  unchanged")
        return
    if step.explanation:
        console.print(f"  why: {step.explanation}")

    groups: dict[str, list[FieldChange]] = {}
    for change in step.changes:
        key = change.path.split(".", 1)[0].split("[", 1)[0]
        groups.setdefault(key, []).append(change)
    for field in step.fields:
        groups.setdefault(field, [])

    for key, changes in groups.items():
        if not changes:
            console.print(f"  {key}: unchanged")
            continue
        console.print(f"  {key}:")
        for change in changes:
            console.print(f"    expected: {_short(change.expected, absent=True)}")
            console.print(f"    actual:   {_short(change.actual, absent=True)}")
            if change.path != key:
                console.print(f"    at:       {change.path}")


def _short(value: Any, *, absent: bool = False) -> str:
    if value is None:
        return "(absent)" if absent else "None"
    sanitized = redact_json(value).value
    try:
        text = json.dumps(sanitized, ensure_ascii=False, sort_keys=True)
    except (TypeError, ValueError):
        return "<unserializable>"
    if len(text) > VALUE_LIMIT:
        return f"{text[: VALUE_LIMIT - 1]}…"
    return text


def _sanitize_text(value: str) -> str:
    sanitized = redact_json(value).value
    if isinstance(sanitized, str):
        return sanitized
    return str(sanitized)


def _write_json(payload: dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(payload, sort_keys=True))
    sys.stdout.write("\n")
