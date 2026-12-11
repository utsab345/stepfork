from __future__ import annotations

from copy import deepcopy

CALENDAR = {
    "calendar_id": "team-core",
    "timezone": "UTC",
    "events": [
        {
            "event_id": "E1",
            "start": "2026-12-12T09:00:00Z",
            "end": "2026-12-12T10:00:00Z",
            "title": "standup",
        },
        {
            "event_id": "E2",
            "start": "2026-12-12T13:00:00Z",
            "end": "2026-12-12T14:00:00Z",
            "title": "design review",
        },
    ],
}

REQUEST = {
    "request_id": "REQ-100",
    "participant": "alex",
    "start": "2026-12-12T09:30:00Z",
    "end": "2026-12-12T10:00:00Z",
    "title": "1:1",
}


class CalendarService:
    def __init__(self) -> None:
        self.calendar = deepcopy(CALENDAR)
        self.request = deepcopy(REQUEST)
        self.calls: list[dict] = []

    def get_request(self) -> dict:
        self.calls.append({"name": "get_request", "args": {}})
        return deepcopy(self.request)

    def list_events(self, calendar_id: str) -> list[dict]:
        self.calls.append({"name": "list_events", "args": {"calendar_id": calendar_id}})
        return deepcopy(self.calendar["events"])

    def create_event(self, calendar_id: str, start: str, end: str, title: str) -> dict:
        self.calls.append(
            {
                "name": "create_event",
                "args": {
                    "calendar_id": calendar_id,
                    "start": start,
                    "end": end,
                    "title": title,
                },
            }
        )
        event = {"event_id": "E3", "start": start, "end": end, "title": title}
        self.calendar["events"].append(event)
        return deepcopy(event)


def _overlaps(start_a: str, end_a: str, start_b: str, end_b: str) -> bool:
    # ISO timestamps with fixed Z format compare lexicographically for this benchmark's fixtures.
    return start_a < end_b and start_b < end_a


def run_case(service: CalendarService):
    req = service.get_request()
    events = service.list_events("team-core")
    conflict = None
    for event in events:
        if _overlaps(req["start"], req["end"], event["start"], event["end"]):
            conflict = event
            break
    if conflict:
        return {
            "status": "rejected",
            "request_id": req["request_id"],
            "reason": "conflict",
            "conflicting_event_id": conflict["event_id"],
            "created_event_id": None,
        }
    created = service.create_event("team-core", req["start"], req["end"], req["title"])
    return {
        "status": "booked",
        "request_id": req["request_id"],
        "reason": "booked",
        "conflicting_event_id": None,
        "created_event_id": created["event_id"],
    }


def case_conflict_detected():
    service = CalendarService()
    result = run_case(service)
    return {
        "case_id": "case_conflict_detected",
        "output": result,
        "tool_calls": service.calls,
    }
