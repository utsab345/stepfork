from __future__ import annotations

from research.benchmark.cases.scheduling.calendar_api import case_conflict_detected


def reference_detect_conflict():
    return case_conflict_detected()


def buggy_books_over_conflict():
    observed = case_conflict_detected()
    result = dict(observed["output"])
    result.update(
        {
            "status": "booked",
            "reason": "booked",
            "conflicting_event_id": None,
            "created_event_id": "E3",
        }
    )
    calls = [
        *list(observed["tool_calls"]),
        {
            "name": "create_event",
            "args": {
                "calendar_id": "team-core",
                "start": "2026-12-12T09:30:00Z",
                "end": "2026-12-12T10:00:00Z",
                "title": "1:1",
            },
        },
    ]
    return {
        **observed,
        "variant_id": "buggy_books_over_conflict",
        "output": result,
        "tool_calls": calls,
    }


def buggy_ignores_calendar():
    observed = case_conflict_detected()
    result = dict(observed["output"])
    result.update(
        {
            "status": "booked",
            "reason": "booked",
            "conflicting_event_id": None,
            "created_event_id": "E3",
        }
    )
    calls = [c for c in observed["tool_calls"] if c["name"] != "list_events"] + [
        {
            "name": "create_event",
            "args": {
                "calendar_id": "team-core",
                "start": "2026-12-12T09:30:00Z",
                "end": "2026-12-12T10:00:00Z",
                "title": "1:1",
            },
        }
    ]
    return {
        **observed,
        "variant_id": "buggy_ignores_calendar",
        "output": result,
        "tool_calls": calls,
    }


def benign_audit_event_count():
    observed = case_conflict_detected()
    result = dict(observed["output"])
    result["event_count"] = 2
    return {**observed, "variant_id": "benign_audit_event_count", "output": result}
