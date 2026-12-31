"""`stepfork evaluate` command."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.markup import escape
from rich.table import Table

from stepfork.evaluation import (
    CheckResult,
    CheckStatus,
    EvaluationError,
    EvaluationReport,
    EvaluationSpec,
    evaluate_bundle,
    evaluate_replay,
    load_evaluation_spec,
)

console = Console()

STATUS_STYLE = {
    CheckStatus.PASSED: "green",
    CheckStatus.FAILED: "red",
    CheckStatus.ERROR: "yellow",
    CheckStatus.SKIPPED: "dim",
    CheckStatus.NOT_EVALUATED: "blue",
}


def evaluate_command(
    path: Annotated[
        Path,
        typer.Argument(
            help="Path to a .sftrace directory bundle.",
            exists=False,
            file_okay=False,
            dir_okay=True,
            readable=True,
        ),
    ],
    spec: Annotated[
        Path,
        typer.Option(
            "--spec",
            "-s",
            help="JSON evaluation specification.",
            exists=True,
            file_okay=True,
            dir_okay=False,
            readable=True,
        ),
    ],
    entrypoint: Annotated[
        str | None,
        typer.Option(
            "--entrypoint",
            "-e",
            help=(
                "Trusted local MODULE:FUNCTION to execute under replay before "
                "evaluating. Omit to evaluate the recorded trace."
            ),
        ),
    ] = None,
    mode: Annotated[
        str,
        typer.Option(
            "--mode",
            help="Replay mode used with --entrypoint: frozen, live, forbidden, manual.",
        ),
    ] = "frozen",
    allow_live_tool: Annotated[
        list[str] | None,
        typer.Option(
            "--allow-live-tool",
            help="Authorize one named tool in live mode; repeat per tool.",
        ),
    ] = None,
    fail_under: Annotated[
        float,
        typer.Option(
            "--fail-under",
            help="Minimum weighted score in [0, 1] required to exit 0.",
        ),
    ] = 1.0,
    output: Annotated[
        Path | None,
        typer.Option("--output", "-o", help="Write the JSON report to this path."),
    ] = None,
    json_output: Annotated[
        bool,
        typer.Option("--json", help="Emit the machine-readable report to stdout."),
    ] = False,
) -> None:
    """Evaluate a recorded trace or a replayed run against a spec.

    Exit codes: 0 all required checks passed and the score met the threshold,
    1 evaluation completed with failures or errors, 2 invalid or unreadable
    input.
    """
    if not 0.0 <= fail_under <= 1.0:
        console.print("[red]--fail-under must be between 0 and 1.[/red]")
        raise typer.Exit(2)
    if allow_live_tool and mode != "live":
        console.print("[red]--allow-live-tool requires --mode live.[/red]")
        raise typer.Exit(2)

    try:
        loaded = load_evaluation_spec(spec)
    except EvaluationError as exc:
        _error("Unable to load evaluation spec.", str(exc), json_output=json_output)
        raise typer.Exit(2) from exc

    try:
        if entrypoint is not None:
            report = evaluate_replay(
                path,
                entrypoint,
                loaded,
                mode=mode,
                allow_live_tools=set(allow_live_tool) if allow_live_tool else None,
                import_root=Path.cwd(),
            )
        else:
            report = evaluate_bundle(path, loaded)
    except EvaluationError as exc:
        _error("Unable to evaluate trace.", str(exc), json_output=json_output)
        raise typer.Exit(2) from exc

    if output is not None:
        try:
            output.write_text(
                report.model_dump_json(indent=2) + "\n",
                encoding="utf-8",
            )
        except OSError as exc:
            _error("Unable to write report.", str(exc), json_output=json_output)
            raise typer.Exit(2) from exc

    if json_output:
        sys.stdout.write(report.model_dump_json())
        sys.stdout.write("\n")
    else:
        print_report(report, spec=loaded, path=path, entrypoint=entrypoint)
        if output is not None:
            console.print(f"Report: {output}")

    success = report.passed and report.score >= fail_under
    raise typer.Exit(0 if success else 1)


def print_report(
    report: EvaluationReport,
    *,
    spec: EvaluationSpec,
    path: Path,
    entrypoint: str | None,
) -> None:
    console.print("[bold]Stepfork Evaluation[/bold]")
    console.print()

    table = Table.grid(padding=(0, 4))
    table.add_column(style="bold")
    table.add_column()
    table.add_row("Spec", report.name)
    if spec.description:
        table.add_row("Description", escape(spec.description))
    table.add_row("Trace", str(path))
    table.add_row("Mode", "replay" if entrypoint else "recorded")
    if entrypoint:
        table.add_row("Entrypoint", entrypoint)
    observation = report.observation
    table.add_row("Agent", escape(observation.agent_name))
    table.add_row("Run status", observation.status.value)
    table.add_row(
        "Calls",
        f"{observation.call_count} total "
        f"({observation.tool_call_count} tool, "
        f"{observation.llm_call_count} LLM)",
    )
    table.add_row(
        "Retrieval",
        f"{observation.retrieval_record_count} record(s), "
        f"{observation.retrieval_item_count} item(s)",
    )
    if observation.execution_error:
        table.add_row("Execution error", escape(observation.execution_error))
    if observation.divergence:
        table.add_row("Divergence", escape(observation.divergence))
    if observation.evidence_error:
        table.add_row("Evidence error", escape(observation.evidence_error))
    console.print(table)
    console.print()

    checks = Table(show_header=True, header_style="bold")
    checks.add_column("Status", no_wrap=True)
    checks.add_column("Kind")
    checks.add_column("Check")
    checks.add_column("Message")
    for check in report.checks:
        checks.add_row(
            _status(check),
            escape(check.kind),
            escape(check.name),
            escape(check.message),
        )
    console.print(checks)
    console.print()

    console.print(
        f"Checks: {report.total} total "
        f"({report.passed_count} passed, {report.failed_count} failed, "
        f"{report.error_count} error, {report.skipped_count} skipped, "
        f"{report.not_evaluated_count} not evaluated)"
    )
    console.print(f"Score: {report.score:.3f}")
    if report.aggregate_status == "inconclusive":
        console.print("[yellow]Result: INCONCLUSIVE[/yellow]")
    elif report.passed:
        console.print("[green]Result: PASSED[/green]")
    else:
        console.print("[red]Result: FAILED[/red]")


def _status(check: CheckResult) -> str:
    style = STATUS_STYLE[check.status]
    return f"[{style}]{check.status.value.upper()}[/{style}]"


def _error(title: str, message: str, *, json_output: bool) -> None:
    if json_output:
        sys.stdout.write(
            json.dumps(
                {"error": title, "message": _sanitize(message)},
                sort_keys=True,
            )
        )
        sys.stdout.write("\n")
        return
    console.print(f"[red]{escape(title)}[/red]")
    console.print(escape(message))


def _sanitize(value: str) -> str:
    return value.replace("\x00", "")
