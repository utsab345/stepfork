"""Check a dated reimbursement claim against the cited version in one retrieval.

This offline pilot expects one structured policy per document ID. Each item
has just document_id and content. The latter holds cap_cents and an ISO
YYYY-MM-DD interval [valid_from, valid_until). The trace contains the tool's
rows and the evidence manifest contains their digests. The evaluator expects
one retrieval call and one evidence record. No language model judges the text.
"""

from __future__ import annotations

from datetime import date

from stepfork.evaluation import CheckResult, CheckStatus, Observation
from stepfork.trace import content_digest, retrieval_item_identity_digest


def supports_cited_cap(observation: Observation, *, as_of: date) -> CheckResult:
    """Require the cited row itself to support the reported cap on the asked date."""

    def result(status: CheckStatus, message: str) -> CheckResult:
        return CheckResult(
            name="cited_cap", kind="custom", status=status, message=message
        )

    unknown = CheckStatus.NOT_EVALUATED
    output = observation.output
    if not isinstance(output, dict) or type(output.get("cap_cents")) is not int:
        return result(CheckStatus.FAILED, "Expected an integer cap in cents.")
    citation = output.get("citation")
    if not isinstance(citation, str) or not citation:
        return result(CheckStatus.FAILED, "Missing citation.")

    if len(observation.calls) != 1 or len(observation.retrieval) != 1:
        return result(unknown, "Expected one retrieval and its tool call.")
    call = observation.calls[0]
    evidence = observation.retrieval[0]
    if call.label != "retrieve_caps" or evidence.event_id != call.call_event_id:
        return result(unknown, "Evidence is not linked to the retrieval call.")
    if not isinstance(call.output, list):
        return result(unknown, "Missing structured retrieval output.")
    if citation not in evidence.document_ids:
        return result(CheckStatus.FAILED, "Citation absent from the retrieved items.")
    rows = [
        row
        for row in call.output
        if isinstance(row, dict) and row.get("document_id") == citation
    ]
    if len(rows) != 1:
        return result(unknown, "Cannot resolve the citation to a unique row.")
    content = rows[0].get("content")
    if not isinstance(content, dict):
        return result(unknown, "Policy content unavailable.")

    # Bind the ID and content together. The flattened ID and digest lists
    # are deduplicated independently, so joining them by position is unsafe.
    digest = retrieval_item_identity_digest(
        {"document_id": citation, "content_digest": content_digest(content)}
    )
    if digest not in evidence.item_digests:
        return result(
            unknown, "Recorded evidence does not identify this policy version."
        )

    start, end = content.get("valid_from"), content.get("valid_until")
    if not isinstance(start, str) or not isinstance(end, str):
        return result(unknown, "Missing validity interval.")
    try:
        first, stop = date.fromisoformat(start), date.fromisoformat(end)
    except ValueError:
        return result(unknown, "Invalid policy date.")
    cap = content.get("cap_cents")
    if first >= stop or type(cap) is not int or cap < 0:
        return result(unknown, "Malformed policy.")
    if not first <= as_of < stop:
        return result(CheckStatus.FAILED, "Policy outside the requested date.")
    if cap != output["cap_cents"]:
        return result(CheckStatus.FAILED, "Cited cap differs from the answer.")
    return result(CheckStatus.PASSED, "Cited policy supports the cap on this date.")
