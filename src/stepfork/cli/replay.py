"""`stepfork replay` command."""

from __future__ import annotations

import asyncio
import inspect
import json
import re
from dataclasses import asdict
from pathlib import Path
from typing import Annotated, Any

import typer
from rich.console import Console
from rich.table import Table

from stepfork.diff.compare import first_difference
from stepfork.export.entrypoint import EntrypointError, resolve_entrypoint
from stepfork.replay import (
    RecordedDependencyError,
    ReplayError,
    ReplaySession,
)
from stepfork.trace import RunEnd, RunStatus, Trace, TraceStorageError
from stepfork.trace.canonical import canonical_json_bytes
from stepfork.trace.jsonable import TraceSerializationError, to_json_value
from stepfork.trace.redaction import redact_json
from stepfork.trace.replay_policy import ReplayPolicy

console = Console()
PREVIEW_LIMIT = 400
FINGERPRINT_RE = re.compile(r"\b[a-f0-9]{64}\b")


def replay_command(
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
    entrypoint: Annotated[
        str,
        typer.Option(
            "--entrypoint",
            "-e",
            help="Trusted local MODULE:FUNCTION to execute under replay.",
        ),
    ],
    mode: Annotated[
        str,
        typer.Option(
            "--mode",
            help="Replay mode: frozen, live, forbidden, manual, or derived.",
        ),
    ] = "frozen",
    allow_live_tool: Annotated[
        list[str] | None,
        typer.Option(
            "--allow-live-tool",
            help="Authorize one named tool to execute in live mode; repeat per tool.",
        ),
    ] = None,
    comparison: Annotated[
        str,
        typer.Option(
            "--comparison",
            help=(
                "Replay comparison strategy. 'strict' preserves recorded call "
                "order; 'dependency-aware' is experimental, requires frozen "
                "mode, and reads dependencies.json from the bundle."
            ),
        ),
    ] = "strict",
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
    verbose: Annotated[
        bool,
        typer.Option("--verbose", help="Show full replay fingerprints."),
    ] = False,
    json_output: Annotated[
        bool,
        typer.Option("--json", help="Emit a machine-readable replay report."),
    ] = False,
) -> None:
    """Execute a trusted entrypoint with dependencies replayed from a trace.

    Only the entrypoint you name is imported and run. Trace bundles are data:
    Stepfork never executes code embedded in a trace.
    """
    try:
        ReplayPolicy(mode)
    except ValueError:
        console.print(f"[red]Invalid replay mode {mode!r}.[/red]")
        raise typer.Exit(2) from None
    if allow_live_tool and mode != "live":
        console.print("[red]--allow-live-tool requires --mode live.[/red]")
        raise typer.Exit(2)
    if comparison not in {"strict", "dependency-aware"}:
        console.print(
            "[red]--comparison must be 'strict' or 'dependency-aware'.[/red]"
        )
        raise typer.Exit(2)
    if comparison == "dependency-aware" and mode != "frozen":
        console.print(
            "[red]--comparison dependency-aware requires --mode frozen.[/red]"
        )
        raise typer.Exit(2)

    try:
        trace = Trace.load(path)
    except TraceStorageError as exc:
        console.print("[red]Unable to read trace.[/red]")
        console.print(_sanitize_text(str(exc)))
        raise typer.Exit(2) from exc

    try:
        entry = resolve_entrypoint(entrypoint, import_root=Path.cwd())
    except EntrypointError as exc:
        console.print("[red]Unable to resolve entrypoint.[/red]")
        console.print(_sanitize_text(str(exc)))
        raise typer.Exit(2) from exc

    divergence: str | None = None
    result_value: Any = None
    agent_exc: BaseException | None = None

    try:
        with ReplaySession.from_trace(
            path,
            mode=mode,
            allow_live_tools=set(allow_live_tool) if allow_live_tool else None,
            comparison=comparison,
            allow_unverified_dependency_metadata=(
                allow_unverified_dependency_metadata
            ),
        ) as replay:
            try:
                if inspect.iscoroutinefunction(entry):
                    result_value = asyncio.run(entry())
                else:
                    result_value = entry()
                    if inspect.isawaitable(result_value):
                        raise TypeError(
                            "entrypoint returned an awaitable from a synchronous "
                            "function; use an async entrypoint"
                        )
            except RecordedDependencyError as exc:
                agent_exc = exc
            except ReplayError as exc:
                divergence = _sanitize_text(str(exc))
            except Exception as exc:
                agent_exc = exc
            if divergence is None:
                try:
                    replay.verify_complete()
                except ReplayError as exc:
                    divergence = _sanitize_text(str(exc))
            matched = replay.matched
            remaining = replay.pending
            summary = replay.summary
    except (ReplayError, ValueError) as exc:
        if json_output:
            _print_json_report(
                trace=trace,
                path=path,
                entrypoint=entrypoint,
                mode=mode,
                summary=None,
                status="failed",
                behavior="NOT RECORDED",
                divergence=_sanitize_text(str(exc)),
                result_value=None,
                agent_exc=None,
                dependency_diverged=True,
                verbose=verbose,
            )
        else:
            console.print("[red]Replay failed before execution.[/red]")
            console.print(_diagnostic(str(exc), verbose=verbose))
        raise typer.Exit(1) from exc

    dependency_diverged = divergence is not None
    status = "completed"
    if divergence is None and agent_exc is not None:
        failure_type = trace.failure.type if trace.failure else None
        raised_type = type(agent_exc).__name__
        if (trace.status is RunStatus.FAILED and raised_type == failure_type) or (
            isinstance(agent_exc, RecordedDependencyError)
            and trace.status is RunStatus.FAILED
            and agent_exc.error_type == failure_type
        ):
            status = "reproduced_failure"
        else:
            recorded = f"status {trace.status.value}"
            if failure_type:
                recorded += f" (failure {failure_type})"
            divergence = (
                f"entrypoint raised {raised_type}: "
                f"{_sanitize_text(str(agent_exc))} but the trace recorded "
                f"{recorded}"
            )
    elif divergence is None and agent_exc is None:
        if trace.status is RunStatus.FAILED:
            divergence = (
                "trace recorded a failed run but the entrypoint completed "
                "without raising"
            )

    behavior = "NOT RECORDED"
    if divergence is None and status == "reproduced_failure":
        behavior = "FAILURE TYPE MATCHED"
    elif divergence is None and agent_exc is None:
        recorded_end = next(
            (event for event in reversed(trace.events) if isinstance(event, RunEnd)),
            None,
        )
        if recorded_end is not None and recorded_end.output is not None:
            try:
                actual = redact_json(to_json_value(result_value)).value
            except TraceSerializationError:
                behavior = "UNVERIFIABLE"
                divergence = (
                    "entrypoint returned a value that cannot be compared as JSON"
                )
            else:
                difference = first_difference(recorded_end.output, actual)
                if difference is None:
                    behavior = "MATCHED"
                else:
                    behavior = "DIFFERENT"
                    field, expected, observed = difference
                    divergence = (
                        f"final result differs from recorded output at {field!r}: "
                        f"recorded {_result_preview(expected)}, "
                        f"actual {_result_preview(observed)}. "
                        "Possible causes include untraced nondeterminism or "
                        "changed local logic."
                    )

    if json_output:
        _print_json_report(
            trace=trace,
            path=path,
            entrypoint=entrypoint,
            mode=mode,
            summary=summary,
            status=status,
            behavior=behavior,
            divergence=divergence,
            result_value=result_value,
            agent_exc=agent_exc,
            dependency_diverged=dependency_diverged,
            verbose=verbose,
        )
    else:
        _print_report(
            trace=trace,
            path=path,
            entrypoint=entrypoint,
            mode=mode,
            matched=matched,
            remaining=remaining,
            status=status,
            divergence=divergence,
            result_value=result_value,
            agent_exc=agent_exc,
            behavior=behavior,
            verbose=verbose,
            dependency_diverged=dependency_diverged,
            summary=summary,
        )

    raise typer.Exit(1 if divergence is not None else 0)


def _print_report(
    *,
    trace: Trace,
    path: Path,
    entrypoint: str,
    mode: str,
    matched: list[Any],
    remaining: int,
    status: str,
    divergence: str | None,
    result_value: Any,
    agent_exc: BaseException | None,
    behavior: str,
    verbose: bool,
    dependency_diverged: bool,
    summary: Any | None = None,
) -> None:
    console.print("[bold]Stepfork Replay[/bold]")
    console.print()

    table = Table.grid(padding=(0, 4))
    table.add_column(style="bold")
    table.add_column()
    table.add_row("Trace", str(path))
    table.add_row("Agent", trace.agent_name)
    table.add_row("Entrypoint", entrypoint)
    table.add_row("Mode", mode)
    console.print(table)
    console.print()

    console.print("[bold]Dependency Calls[/bold]")
    stale_count = 0
    unavailable_count = 0
    if not matched:
        console.print("  (no dependency calls matched)")
    else:
        for item in matched:
            evidence = getattr(item, "evidence", "recorded")
            label = item.action
            if evidence == "potentially_stale":
                stale_count += 1
                label = f"{item.action}, potentially stale"
            elif evidence == "freshly_executed":
                label = f"{item.action}, freshly executed"
            elif evidence == "unavailable":
                unavailable_count += 1
                label = f"{item.action}, unavailable"
            console.print(
                f"  {item.index + 1}. {item.kind} {item.label} [green]({label})[/green]"
            )
    if stale_count:
        console.print(
            f"  [yellow]{stale_count} substituted call(s) marked potentially stale "
            "because an upstream fork override changed earlier recorded state."
            "[/yellow]"
        )
    if unavailable_count:
        console.print(
            f"  [yellow]{unavailable_count} call(s) marked unavailable because "
            "fork provenance or parent-bundle verification could not be trusted."
            "[/yellow]"
        )
    if remaining:
        console.print(f"  [yellow]{remaining} recorded call(s) unmatched[/yellow]")
    console.print(
        f"Dependency matching: {'DIVERGED' if dependency_diverged else 'COMPLETE'}"
    )
    if summary is not None:
        count = len(summary.evidence)
        console.print(
            "Evidence: [cyan]HISTORICAL[/cyan] "
            f"{summary.evidence_status} ({count} record(s) from the bundle; "
            "not a check of current external sources)"
        )
        if summary.evidence_error:
            console.print(
                "  [yellow]evidence unavailable: "
                f"{_diagnostic(summary.evidence_error, verbose=verbose)}[/yellow]"
            )
    console.print()

    if agent_exc:
        execution = "RAISED"
    elif dependency_diverged:
        execution = "INTERRUPTED"
    else:
        execution = "COMPLETED"
    console.print(f"Execution: {execution}")
    stale_count = sum(
        1
        for item in matched
        if getattr(item, "evidence", "recorded") == "potentially_stale"
    )
    unavailable_count = sum(
        1 for item in matched if getattr(item, "evidence", "recorded") == "unavailable"
    )
    console.print(f"Recorded behavior: {behavior}")
    if stale_count:
        console.print(
            "Evidence: [yellow]POTENTIALLY STALE[/yellow] "
            f"({stale_count} substituted call(s) after an upstream fork override)"
        )
    if unavailable_count:
        console.print(
            "Evidence: [yellow]UNAVAILABLE[/yellow] "
            f"({unavailable_count} call(s) with untrusted provenance)"
        )

    if divergence is not None:
        console.print("Status: [red]DIVERGED[/red]")
        console.print(_diagnostic(divergence, verbose=verbose))
        console.print()
        return

    if status == "reproduced_failure" and agent_exc is not None:
        console.print(
            f"Status: [yellow]REPRODUCED FAILURE[/yellow] ({type(agent_exc).__name__})"
        )
    elif unavailable_count:
        console.print("Status: [yellow]COMPLETED WITH UNAVAILABLE EVIDENCE[/yellow]")
        console.print(
            "  Fork provenance or parent-bundle verification could not be trusted; "
            "substituted outputs are not verified evidence."
        )
    elif stale_count:
        console.print(
            "Status: [yellow]COMPLETED WITH POTENTIALLY STALE OUTPUTS[/yellow]"
        )
        console.print(
            "  Fresh execution is unavailable in this mode; substituted stale "
            "outputs are not verified against the modified path."
        )
    else:
        console.print("Status: [green]COMPLETED[/green]")

    console.print(f"Final result: {_result_preview(result_value)}")
    console.print()


def _result_preview(value: Any) -> str:
    if value is None:
        return "None"
    try:
        payload = to_json_value(value)
        text = canonical_json_bytes(payload).decode("utf-8", errors="replace")
    except TraceSerializationError:
        return f"<non-serializable {type(value).__name__}>"
    except TypeError:
        return "<non-serializable>"
    sanitized = _sanitize_text(text)
    if len(sanitized) > PREVIEW_LIMIT:
        return f"{sanitized[: PREVIEW_LIMIT - 1]}…"
    return sanitized


def _sanitize_text(value: str) -> str:
    sanitized = redact_json(value).value
    if isinstance(sanitized, str):
        return sanitized
    return str(sanitized)


def _diagnostic(value: str, *, verbose: bool) -> str:
    sanitized = _sanitize_text(value)
    if verbose:
        return sanitized
    return FINGERPRINT_RE.sub(lambda match: f"{match.group()[:12]}…", sanitized)


def _print_json_report(
    *,
    trace: Trace,
    path: Path,
    entrypoint: str,
    mode: str,
    summary: Any | None,
    status: str,
    behavior: str,
    divergence: str | None,
    result_value: Any,
    agent_exc: BaseException | None,
    dependency_diverged: bool,
    verbose: bool,
) -> None:
    payload = {
        "trace": str(path),
        "agent": trace.agent_name,
        "entrypoint": entrypoint,
        "mode": mode,
        "status": status,
        "behavior": behavior,
        "dependency_diverged": dependency_diverged,
        "divergence": _diagnostic(divergence, verbose=verbose) if divergence else None,
        "result": _json_safe_result(result_value),
        "error": (
            {
                "type": type(agent_exc).__name__,
                "message": _sanitize_text(str(agent_exc)),
            }
            if agent_exc is not None
            else None
        ),
        "summary": _summary_to_json(summary),
    }
    typer.echo(json.dumps(payload, sort_keys=True))


def _json_safe_result(value: Any) -> Any:
    if value is None:
        return None
    try:
        return to_json_value(value)
    except TraceSerializationError:
        return {"__unserializable__": type(value).__name__}


def _summary_to_json(summary: Any | None) -> dict[str, Any] | None:
    if summary is None:
        return None
    return {
        "mode": summary.mode,
        "total": summary.total,
        "diverged_at": summary.diverged_at,
        "hybrid": summary.hybrid,
        "matched": [_matched_call_to_json(call) for call in summary.matched],
        "remaining": list(summary.remaining),
        "replayed_calls": [
            _matched_call_to_json(call) for call in summary.replayed_calls
        ],
        "executed_calls": [
            _executed_call_to_json(call) for call in summary.executed_calls
        ],
        "potentially_stale_calls": [
            _matched_call_to_json(call) for call in summary.potentially_stale_calls
        ],
        "freshly_executed_calls": [
            _matched_call_to_json(call) for call in summary.freshly_executed_calls
        ],
        "unavailable_evidence_calls": [
            _matched_call_to_json(call) for call in summary.unavailable_evidence_calls
        ],
        "provenance": summary.provenance.__dict__ if summary.provenance else None,
        "evidence": [asdict(observation) for observation in summary.evidence],
        "evidence_status": summary.evidence_status,
        "evidence_error": summary.evidence_error,
    }


def _matched_call_to_json(call: Any) -> dict[str, Any]:
    return {
        "index": call.index,
        "kind": call.kind,
        "label": call.label,
        "action": call.action,
        "evidence": call.evidence,
        "stale_reason": call.stale_reason,
        "call_event_id": call.call_event_id,
        "input_digest": call.input_digest,
        "recorded_output_digest": call.recorded_output_digest,
        "replacement_output_digest": call.replacement_output_digest,
    }


def _executed_call_to_json(call: Any) -> dict[str, Any]:
    return {
        "index": call.index,
        "kind": call.kind,
        "label": call.label,
        "status": call.status.value if call.status is not None else None,
        "action": call.action,
        "evidence": call.evidence,
        "stale_reason": call.stale_reason,
        "call_event_id": call.call_event_id,
        "input_digest": call.input_digest,
        "recorded_output_digest": call.recorded_output_digest,
        "replacement_output_digest": call.replacement_output_digest,
        "output": call.output,
        "error_type": call.error_type,
        "error_message": call.error_message,
    }
