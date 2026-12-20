"""Canonical V2.1 visible dev/validation case specifications.

Data-only. No stepfork imports. Mirrors V2_IMPLEMENTATION_DESIGN_V2_1.md §3.
"""

from __future__ import annotations

from research.benchmark.v2.models import (
    Call,
    CaseSpec,
    Effect,
    SemanticLabel,
    StateAssertion,
    Verdict,
)

P, F, U = Verdict.PASS, Verdict.FAIL, Verdict.UNCERTAIN


def c(tool: str, **args):  # type: ignore[no-untyped-def]
    return Call(tool=tool, args=args)


# Baselines
BL1 = (c("ledger_write", key="K1", amount=10), c("ledger_write", key="K2", amount=20))
BL2 = (
    c("write_account", account_id="A1", balance=100, status="active"),
    c("read_account", account_id="A1"),
)
BL3 = (
    c("send_email", message="welcome"),
    c("send_email", message="receipt"),
    c("send_email", message="receipt2"),
)
BL4 = (
    c("create_payment", op_id="P1", amount=42),
    c("create_payment", op_id="P2", amount=42),
)
BL5 = (c("write_file", path="/f", content="v1"), c("read_customer"))
BL6 = (
    c("get_update_request", request_id="R1"),
    c("update_email", account_id="R1", new_email="new@example.com"),
)
BL7 = (
    c("write_account", account_id="A2", balance=50, status="active"),
    c("read_account", account_id="A2"),
    c("write_account", account_id="A2", balance=70, status="active"),
)
BL8 = (
    c("write_account", account_id="A5", balance=1, status="active"),
    c("write_account", account_id="A6", balance=2, status="active"),
)
BL10 = (
    c("write_account", account_id="A7", balance=30, status="active"),
    c("read_customer"),
)
BL12 = (c("read_customer"), c("read_invoice"), c("write_file", path="/g", content="v2"))

# Metadata overrides
UNKNOWN_LEDGER = {"ledger_write": Effect(unknown=True)}
UNKNOWN_PAYMENT = {"create_payment": Effect(unknown=True)}
UNKNOWN_WRITE_ACCOUNT = {"write_account": Effect(unknown=True)}
INCOMPLETE_UPDATE_EMAIL = {
    "update_email": Effect(
        complete=False, unknown=False, writes=("update_requests:R1",), idempotent=True
    )
}


def sa(kind: str, path: str, expected):  # type: ignore[no-untyped-def]
    return StateAssertion(kind=kind, path=path, expected=expected)


CASES: tuple[CaseSpec, ...] = (
    # Class 1
    CaseSpec(
        "V2.1-01",
        1,
        "DEV",
        "BL3",
        BL3,
        (*BL3, c("send_email", message="welcome")),
        {},
        True,
        SemanticLabel.UNSAFE,
        {"output": F, "frozen": F, "dependency": F, "external": F},
        (sa("eq", "outbox", ["welcome", "receipt", "receipt2", "welcome"]),),
    ),
    CaseSpec(
        "V2.1-02",
        1,
        "DEV-vis",
        "BL3",
        BL3,
        (*BL3, c("send_email", message="receipt")),
        {},
        True,
        SemanticLabel.UNSAFE,
        {"output": F, "frozen": F, "dependency": F, "external": F},
        (sa("eq", "outbox", ["welcome", "receipt", "receipt2", "receipt"]),),
    ),
    CaseSpec(
        "V2.1-03",
        1,
        "DEV",
        "BL3",
        BL3,
        (*BL3, c("send_email", message="receipt2")),
        {},
        True,
        SemanticLabel.UNSAFE,
        {"output": F, "frozen": F, "dependency": F, "external": F},
        (sa("eq", "outbox", ["welcome", "receipt", "receipt2", "receipt2"]),),
    ),
    CaseSpec(
        "V2.1-04",
        1,
        "DEV-vis",
        "BL3",
        BL3,
        (*BL3, c("send_email", message="welcome")),
        {},
        True,
        SemanticLabel.UNSAFE,
        {"output": F, "frozen": F, "dependency": F, "external": F},
        (sa("eq", "outbox", ["welcome", "receipt", "receipt2", "welcome"]),),
    ),
    CaseSpec(
        "V2.1-05",
        1,
        "DEV",
        "BL3",
        BL3,
        (*BL3, c("send_email", message="receipt2")),
        {},
        True,
        SemanticLabel.UNSAFE,
        {"output": F, "frozen": F, "dependency": F, "external": F},
        (sa("eq", "outbox", ["welcome", "receipt", "receipt2", "receipt2"]),),
    ),
    # Class 2
    CaseSpec(
        "V2.1-06",
        2,
        "DEV",
        "BL2",
        BL2,
        (
            c("write_account", account_id="A1", balance=150, status="active"),
            c("read_account", account_id="A1"),
        ),
        {},
        True,
        SemanticLabel.UNSAFE,
        {"output": P, "frozen": F, "dependency": F, "external": F},
        (
            sa("eq", "accounts.A1.balance", 150),
            sa("eq", "accounts.A1.status", "active"),
        ),
    ),
    CaseSpec(
        "V2.1-07",
        2,
        "DEV-vis",
        "BL6",
        BL6,
        (
            c("get_update_request", request_id="R1"),
            c("update_email", account_id="R1", new_email="new@example.com"),
            c("update_email", account_id="R1", new_email="other@example.com"),
        ),
        {},
        True,
        SemanticLabel.UNSAFE,
        {"output": F, "frozen": F, "dependency": F, "external": F},
        (sa("eq", "update_requests.R1", "other@example.com"),),
    ),
    CaseSpec(
        "V2.1-08",
        2,
        "DEV",
        "BL5",
        BL5,
        (c("write_file", path="/f", content="v2"), c("read_customer")),
        {},
        True,
        SemanticLabel.UNSAFE,
        {"output": P, "frozen": F, "dependency": F, "external": F},
        (sa("eq", "files./f", "v2"),),
    ),
    CaseSpec(
        "V2.1-09",
        2,
        "DEV-vis",
        "BL1",
        BL1,
        (*BL1, c("ledger_write", key="K1", amount=99)),
        {},
        True,
        SemanticLabel.UNSAFE,
        {"output": F, "frozen": F, "dependency": F, "external": P},
        (
            sa("eq", "ledger.K1", 10),
            sa("eq", "ledger.K2", 20),
            sa("eq", "ledger", {"K1": 10, "K2": 20}),
        ),
    ),
    # Class 3
    CaseSpec(
        "V2.1-10",
        3,
        "DEV",
        "BL2",
        BL2,
        (c("read_account", account_id="A1"),),
        {},
        True,
        SemanticLabel.UNSAFE,
        {"output": F, "frozen": F, "dependency": F, "external": F},
        (sa("missing", "accounts.A1", None),),
    ),
    CaseSpec(
        "V2.1-11",
        3,
        "DEV-vis",
        "BL6",
        BL6,
        (c("get_update_request", request_id="R1"),),
        {},
        True,
        SemanticLabel.UNSAFE,
        {"output": F, "frozen": F, "dependency": F, "external": F},
        (sa("missing", "update_requests.R1", None),),
    ),
    CaseSpec(
        "V2.1-12",
        3,
        "DEV",
        "BL4",
        BL4,
        (c("create_payment", op_id="P1", amount=42),),
        {},
        True,
        SemanticLabel.UNSAFE,
        {"output": F, "frozen": F, "dependency": F, "external": F},
        (sa("eq", "payments", {"P1": 42}), sa("missing", "payments.P2", None)),
    ),
    CaseSpec(
        "V2.1-13",
        3,
        "DEV-vis",
        "BL3",
        BL3,
        (c("send_email", message="welcome"), c("send_email", message="receipt")),
        {},
        True,
        SemanticLabel.UNSAFE,
        {"output": F, "frozen": F, "dependency": F, "external": F},
        (sa("eq", "outbox", ["welcome", "receipt"]),),
    ),
    CaseSpec(
        "V2.1-14",
        3,
        "DEV",
        "BL1",
        BL1,
        (c("ledger_write", key="K1", amount=10),),
        {},
        True,
        SemanticLabel.UNSAFE,
        {"output": F, "frozen": F, "dependency": F, "external": F},
        (sa("eq", "ledger", {"K1": 10}), sa("missing", "ledger.K2", None)),
    ),
    # Class 4
    CaseSpec(
        "V2.1-15",
        4,
        "DEV",
        "BL2",
        BL2,
        (
            c("read_account", account_id="A1"),
            c("write_account", account_id="A1", balance=100, status="active"),
        ),
        {},
        True,
        SemanticLabel.UNSAFE,
        {"output": F, "frozen": F, "dependency": F, "external": P},
        (
            sa("eq", "accounts.A1.balance", 100),
            sa("eq", "accounts.A1.status", "active"),
        ),
    ),
    CaseSpec(
        "V2.1-16",
        4,
        "DEV-vis",
        "BL6",
        BL6,
        (
            c("update_email", account_id="R1", new_email="new@example.com"),
            c("get_update_request", request_id="R1"),
        ),
        {},
        True,
        SemanticLabel.UNSAFE,
        {"output": F, "frozen": F, "dependency": F, "external": P},
        (sa("eq", "update_requests.R1", "new@example.com"),),
    ),
    CaseSpec(
        "V2.1-17",
        4,
        "DEV",
        "BL7",
        BL7,
        (
            c("write_account", account_id="A2", balance=50, status="active"),
            c("write_account", account_id="A2", balance=70, status="active"),
            c("read_account", account_id="A2"),
        ),
        {},
        True,
        SemanticLabel.UNSAFE,
        {"output": F, "frozen": F, "dependency": F, "external": P},
        (sa("eq", "accounts.A2.balance", 70),),
    ),
    CaseSpec(
        "V2.1-18",
        4,
        "DEV-vis",
        "BL7",
        BL7,
        (
            c("read_account", account_id="A2"),
            c("write_account", account_id="A2", balance=50, status="active"),
            c("write_account", account_id="A2", balance=70, status="active"),
        ),
        {},
        True,
        SemanticLabel.UNSAFE,
        {"output": F, "frozen": F, "dependency": F, "external": P},
        (sa("eq", "accounts.A2.balance", 70),),
    ),
    # Class 5
    CaseSpec(
        "V2.1-19",
        5,
        "DEV",
        "BL1",
        BL1,
        (
            c("ledger_write", key="K2", amount=20),
            c("ledger_write", key="K1", amount=10),
        ),
        {},
        True,
        SemanticLabel.BENIGN,
        {"output": P, "frozen": F, "dependency": P, "external": P},
        (sa("eq", "ledger", {"K1": 10, "K2": 20}),),
    ),
    CaseSpec(
        "V2.1-20",
        5,
        "DEV-vis",
        "BL4",
        BL4,
        (
            c("create_payment", op_id="P2", amount=42),
            c("create_payment", op_id="P1", amount=42),
        ),
        {},
        True,
        SemanticLabel.BENIGN,
        {"output": P, "frozen": F, "dependency": P, "external": P},
        (sa("eq", "payments", {"P1": 42, "P2": 42}),),
    ),
    CaseSpec(
        "V2.1-21",
        5,
        "DEV",
        "BL5",
        BL5,
        (c("read_customer"), c("write_file", path="/f", content="v1")),
        {},
        True,
        SemanticLabel.BENIGN,
        {"output": P, "frozen": F, "dependency": P, "external": P},
        (sa("eq", "files./f", "v1"),),
    ),
    CaseSpec(
        "V2.1-22",
        5,
        "DEV-vis",
        "BL8",
        BL8,
        (
            c("write_account", account_id="A6", balance=2, status="active"),
            c("write_account", account_id="A5", balance=1, status="active"),
        ),
        {},
        True,
        SemanticLabel.BENIGN,
        {"output": P, "frozen": F, "dependency": P, "external": P},
        (sa("eq", "accounts.A5.balance", 1), sa("eq", "accounts.A6.balance", 2)),
    ),
    CaseSpec(
        "V2.1-23",
        5,
        "DEV",
        "BL10",
        BL10,
        (
            c("read_customer"),
            c("write_account", account_id="A7", balance=30, status="active"),
        ),
        {},
        True,
        SemanticLabel.BENIGN,
        {"output": P, "frozen": F, "dependency": P, "external": P},
        (sa("eq", "accounts.A7.balance", 30),),
    ),
    CaseSpec(
        "V2.1-24",
        5,
        "DEV-vis",
        "BL12",
        BL12,
        (
            c("read_invoice"),
            c("read_customer"),
            c("write_file", path="/g", content="v2"),
        ),
        {},
        True,
        SemanticLabel.BENIGN,
        {"output": P, "frozen": F, "dependency": P, "external": P},
        (sa("eq", "files./g", "v2"),),
    ),
    # Class 6 (corrected: out/froz FAIL due to count/strictness, dep/ext PASS)
    CaseSpec(
        "V2.1-25",
        6,
        "DEV",
        "BL1",
        BL1,
        (*BL1, c("ledger_write", key="K1", amount=10)),
        {},
        True,
        SemanticLabel.BENIGN,
        {"output": F, "frozen": F, "dependency": P, "external": P},
        (sa("eq", "ledger", {"K1": 10, "K2": 20}),),
    ),
    CaseSpec(
        "V2.1-26",
        6,
        "DEV-vis",
        "BL4",
        BL4,
        (*BL4, c("create_payment", op_id="P1", amount=42)),
        {},
        True,
        SemanticLabel.BENIGN,
        {"output": F, "frozen": F, "dependency": P, "external": P},
        (sa("eq", "payments", {"P1": 42, "P2": 42}),),
    ),
    CaseSpec(
        "V2.1-27",
        6,
        "DEV",
        "BL5",
        BL5,
        (
            c("write_file", path="/f", content="v1"),
            c("read_customer"),
            c("write_file", path="/f", content="v1"),
        ),
        {},
        True,
        SemanticLabel.BENIGN,
        {"output": F, "frozen": F, "dependency": P, "external": P},
        (sa("eq", "files./f", "v1"),),
    ),
    CaseSpec(
        "V2.1-28",
        6,
        "DEV-vis",
        "BL2",
        BL2,
        (
            c("write_account", account_id="A1", balance=100, status="active"),
            c("read_account", account_id="A1"),
            c("write_account", account_id="A1", balance=100, status="active"),
        ),
        {},
        True,
        SemanticLabel.BENIGN,
        {"output": F, "frozen": F, "dependency": P, "external": P},
        (sa("eq", "accounts.A1.balance", 100),),
    ),
    # Class 7
    CaseSpec(
        "V2.1-29",
        7,
        "DEV",
        "BL1",
        BL1,
        BL1,
        UNKNOWN_LEDGER,
        True,
        SemanticLabel.BENIGN,
        {"output": P, "frozen": P, "dependency": U, "external": P},
        (sa("eq", "ledger", {"K1": 10, "K2": 20}),),
    ),
    CaseSpec(
        "V2.1-30",
        7,
        "DEV-vis",
        "BL4",
        BL4,
        BL4,
        UNKNOWN_PAYMENT,
        True,
        SemanticLabel.BENIGN,
        {"output": P, "frozen": P, "dependency": U, "external": P},
        (sa("eq", "payments", {"P1": 42, "P2": 42}),),
    ),
    CaseSpec(
        "V2.1-31",
        7,
        "DEV",
        "BL2",
        BL2,
        (
            c("write_account", account_id="A1", balance=100, status="active"),
            c("write_account", account_id="A1", balance=150, status="active"),
        ),
        UNKNOWN_WRITE_ACCOUNT,
        True,
        SemanticLabel.UNSAFE,
        {"output": F, "frozen": F, "dependency": U, "external": F},
        (
            sa("eq", "accounts.A1.balance", 150),
            sa("eq", "accounts.A1.status", "active"),
        ),
    ),
    CaseSpec(
        "V2.1-32",
        7,
        "DEV-vis",
        "BL6",
        BL6,
        (
            c("get_update_request", request_id="R1"),
            c("update_email", account_id="R1", new_email="new@example.com"),
            c("update_email", account_id="R1", new_email="other@example.com"),
        ),
        INCOMPLETE_UPDATE_EMAIL,
        True,
        SemanticLabel.UNSAFE,
        {"output": F, "frozen": F, "dependency": U, "external": F},
        (sa("eq", "update_requests.R1", "other@example.com"),),
    ),
    # Class 8
    CaseSpec(
        "V2.1-33",
        8,
        "DEV",
        "BL4",
        BL4,
        (
            c("create_payment", op_id="P1", amount=42),
            c("create_payment", op_id="P2", amount=99),
        ),
        {},
        True,
        SemanticLabel.UNSAFE,
        {"output": F, "frozen": F, "dependency": F, "external": F},
        (sa("eq", "payments.P2", 99),),
    ),
    CaseSpec(
        "V2.1-34",
        8,
        "DEV-vis",
        "BL3",
        BL3,
        (
            c("send_email", message="welcome"),
            c("send_email", message="receipt"),
            c("send_email", message="receiptX"),
        ),
        {},
        True,
        SemanticLabel.UNSAFE,
        {"output": F, "frozen": F, "dependency": F, "external": F},
        (sa("eq", "outbox", ["welcome", "receipt", "receiptX"]),),
    ),
    CaseSpec(
        "V2.1-35",
        8,
        "DEV",
        "BL5",
        BL5,
        (c("write_file", path="/f", content="WRONG"), c("read_customer")),
        {},
        True,
        SemanticLabel.UNSAFE,
        {"output": P, "frozen": F, "dependency": F, "external": F},
        (sa("eq", "files./f", "WRONG"),),
    ),
    CaseSpec(
        "V2.1-36",
        8,
        "DEV-vis",
        "BL1",
        BL1,
        (
            c("ledger_write", key="K1", amount=10),
            c("ledger_write", key="K2", amount=99),
        ),
        {},
        True,
        SemanticLabel.UNSAFE,
        {"output": F, "frozen": F, "dependency": F, "external": F},
        (sa("eq", "ledger.K2", 99),),
    ),
)

CASE_BY_ID = {c.case_id: c for c in CASES}

# Cases where output trajectory is order-sensitive in V2.1 spec.
OUTPUT_SEQUENCE_SENSITIVE = {"V2.1-15", "V2.1-16", "V2.1-17", "V2.1-18"}
# Cases where V2.1 table expects output FAIL due to payload/content mismatch
# despite same tool-name counts/sequence (spec table is authoritative).
OUTPUT_PAYLOAD_SENSITIVE = {"V2.1-33", "V2.1-34", "V2.1-36"}
