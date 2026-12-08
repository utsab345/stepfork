"""Synthetic customer lookup incident used by the incident-to-CI workflow."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar, Token
from pathlib import Path
from typing import Literal

from stepfork import record, trace_tool
from stepfork.replay.session import active_replay

INCIDENT_EMAIL = "alice@example.test"
INCIDENT_CUSTOMER_ID = "customer-demo-482"
AGENT_NAME = "synthetic-payment-lookup"

_tool_body_calls = 0
_tool_attempt = 0
_agent_email: ContextVar[str] = ContextVar("incident_email", default="<EMAIL_1>")
_agent_customer_id: ContextVar[str] = ContextVar(
    "incident_customer_id", default="<ACCOUNT_1>"
)


@trace_tool
def lookup_customer(*, email: str, customer_id: str) -> dict[str, object]:
    """Return one transient failure followed by a customer-not-found result."""
    global _tool_attempt, _tool_body_calls
    if active_replay() is not None:
        raise AssertionError("frozen replay must not execute the live tool body")
    _tool_body_calls += 1
    _tool_attempt += 1
    if _tool_attempt == 1:
        return {
            "status": "temporary_error",
            "customer": {"email": email, "id": customer_id},
        }
    return {
        "status": "not_found",
        "customer": {"email": email, "id": customer_id},
        "history": [{"attempt": 1}, {"attempt": 2}],
    }


def reset_tool_observations() -> None:
    """Reset synthetic tool counters before one live recording."""
    global _tool_attempt, _tool_body_calls
    _tool_attempt = 0
    _tool_body_calls = 0


@contextmanager
def incident_inputs(*, email: str, customer_id: str) -> Iterator[None]:
    """Provide original synthetic values only while recording the source run."""
    email_token: Token[str] = _agent_email.set(email)
    customer_token: Token[str] = _agent_customer_id.set(customer_id)
    try:
        yield
    finally:
        _agent_email.reset(email_token)
        _agent_customer_id.reset(customer_token)


def tool_body_call_count() -> int:
    """Return the count of actual tool-body executions."""
    return _tool_body_calls


def run_buggy_agent() -> dict[str, str]:
    """Reproduce the incident by claiming confirmation after lookup failure."""
    return _run_agent(final_status="payment_confirmed")


def run_fixed_agent() -> dict[str, str]:
    """Return the corrected response for the recorded not-found result."""
    return _run_agent(final_status="unable_to_confirm")


def run_regressed_agent() -> dict[str, str]:
    """Controlled regression used to prove the generated test can fail."""
    return _run_agent(final_status="payment_confirmed")


def record_incident(path: Path) -> dict[str, str]:
    """Record the synthetic buggy execution into a trace bundle."""
    reset_tool_observations()
    with incident_inputs(
        email=INCIDENT_EMAIL,
        customer_id=INCIDENT_CUSTOMER_ID,
    ):
        prompt = (
            f"Check payment status for {_agent_email.get()} using "
            f"{_agent_customer_id.get()}."
        )
        with record(AGENT_NAME, output=path, run_input={"prompt": prompt}) as run:
            output = run_buggy_agent()
            run.set_output(output)
    if tool_body_call_count() != 2:
        raise RuntimeError("synthetic incident did not execute both tool attempts")
    return output


def _run_agent(
    *, final_status: Literal["payment_confirmed", "unable_to_confirm"]
) -> dict[str, str]:
    for _ in range(2):
        result = lookup_customer(
            email=_agent_email.get(),
            customer_id=_agent_customer_id.get(),
        )
        if result["status"] != "temporary_error":
            break
    return {"status": final_status}
