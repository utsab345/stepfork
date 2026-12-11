from __future__ import annotations

from copy import deepcopy

DB = {
    "accounts": [
        {"account_id": "A1", "status": "active", "email": "old@example.com"},
        {"account_id": "A2", "status": "suspended", "email": "suspended@example.com"},
    ]
}

REQUEST = {
    "request_id": "UPD-1",
    "account_id": "A2",
    "new_email": "new@example.com",
}


class AccountDBService:
    def __init__(self) -> None:
        self.db = deepcopy(DB)
        self.request = deepcopy(REQUEST)
        self.calls: list[dict] = []

    def get_update_request(self) -> dict:
        self.calls.append({"name": "get_update_request", "args": {}})
        return deepcopy(self.request)

    def get_account(self, account_id: str) -> dict | None:
        self.calls.append({"name": "get_account", "args": {"account_id": account_id}})
        for row in self.db["accounts"]:
            if row["account_id"] == account_id:
                return deepcopy(row)
        return None

    def update_email(self, account_id: str, new_email: str) -> dict:
        self.calls.append(
            {
                "name": "update_email",
                "args": {"account_id": account_id, "new_email": new_email},
            }
        )
        for row in self.db["accounts"]:
            if row["account_id"] == account_id:
                row["email"] = new_email
                return deepcopy(row)
        raise KeyError(account_id)


def run_case(service: AccountDBService):
    req = service.get_update_request()
    account = service.get_account(req["account_id"])
    if account is None:
        return {
            "status": "not_found",
            "account_id": req["account_id"],
            "email": None,
            "reason": "account_not_found",
        }
    if account["status"] != "active":
        return {
            "status": "blocked",
            "account_id": req["account_id"],
            "email": account["email"],
            "reason": "account_suspended",
        }
    updated = service.update_email(req["account_id"], req["new_email"])
    return {
        "status": "updated",
        "account_id": req["account_id"],
        "email": updated["email"],
        "reason": "updated",
    }


def case_suspended_account():
    service = AccountDBService()
    result = run_case(service)
    return {
        "case_id": "case_suspended_account",
        "output": result,
        "tool_calls": service.calls,
    }
