"""`stepfork mutate` command."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.table import Table

from stepfork.evaluation import EvaluationError, load_evaluation_spec
from stepfork.mutation.api import run_mutation_campaign
from stepfork.mutation.models import MutationError, MutationKind, MutationReport

console = Console()


def mutate_command(
    path: Annotated[
        Path,
        typer.Argument(help="Path to a .sftrace directory bundle."),
    ],
    spec: Annotated[
        Path,
        typer.Option("--spec", "-s", help="JSON evaluation specification."),
    ],
    max_mutations: Annotated[
        int,
        typer.Option("--max", min=1, help="Maximum number of mutations to run."),
    ] = 50,
    kind: Annotated[
        list[MutationKind] | None,
        typer.Option("--kind", help="Mutation kind to include; repeatable."),
    ] = None,
    output: Annotated[
        Path | None,
        typer.Option("--output", "-o", help="Write the JSON report to this path."),
    ] = None,
    json_output: Annotated[
        bool,
        typer.Option("--json", help="Emit the machine-readable report to stdout."),
    ] = False,
) -> None:
    """Measure whether an evaluation spec detects controlled trace changes.

    Exit codes: 0 all generated mutations were detected, 1 at least one
    applicable mutation survived, 2 invalid input or an unreadable trace.
    """
    try:
        loaded = load_evaluation_spec(spec)
        report = run_mutation_campaign(
            path,
            loaded,
            kinds=kind,
            max_mutations=max_mutations,
        )
    except (EvaluationError, MutationError) as exc:
        message = f"Unable to run mutation campaign: {exc}"
        if json_output:
            sys.stdout.write(f'{{"error": {json.dumps(message)}}}\n')
        else:
            console.print(f"[red]{message}[/red]")
        raise typer.Exit(2) from exc

    if output is not None:
        try:
            output.write_text(report.model_dump_json(indent=2) + "\n", encoding="utf-8")
        except OSError as exc:
            console.print(f"[red]Unable to write report: {exc}[/red]")
            raise typer.Exit(2) from exc

    if json_output:
        sys.stdout.write(report.model_dump_json() + "\n")
    else:
        print_report(report, path)
    raise typer.Exit(0 if report.passed else 1)


def print_report(report: MutationReport, path: Path) -> None:
    """Print a compact mutation campaign summary."""
    console.print("[bold]Stepfork Mutation Report[/bold]")
    table = Table(show_header=False)
    table.add_column(style="bold")
    table.add_column()
    table.add_row("Trace", str(path))
    table.add_row("Spec", report.spec_name)
    table.add_row("Mutations", str(report.total))
    table.add_row("Detected", str(report.killed))
    table.add_row("Survived", str(report.survived))
    table.add_row("Invalid", str(report.invalid))
    table.add_row("Score", f"{report.score:.1%}")
    console.print(table)
