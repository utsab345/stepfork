"""Deterministic V2.1 visible-case baseline/candidate generator.

Uses real Stepfork recording (`record` + `@trace_tool`) and real tool execution.
Produces per-case baseline/candidate trace bundles, dependency metadata sidecars,
state receipts, and a manifest. Does not evaluate verdicts or modify oracle labels.
"""

from __future__ import annotations

import hashlib
import json
import os
import platform
import sqlite3
from collections.abc import Callable
from contextlib import closing
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from research.benchmark.v2.cases import CASES
from research.benchmark.v2.models import Call, CaseSpec
from stepfork import record, trace_tool
from stepfork.dependency import ToolEffect as SFEffect
from stepfork.dependency import TraceDependencyMetadata, write_dependency_metadata
from stepfork.trace import Trace

GENERATOR_VERSION = "v2.3-dev-generator"
GENERATOR_SEED = 20260319  # fixed seed; generation is deterministic from V2.1 specs

# ---------------- state (isolated per execution via ContextVar) ----------------


@dataclass
class ExecContext:
    db_path: Path
    fs_root: Path


_CURRENT: ContextVar[ExecContext | None] = ContextVar("v2_gen_ctx", default=None)


def _ctx() -> ExecContext:
    ctx = _CURRENT.get()
    if ctx is None:
        raise RuntimeError("no active execution context")
    return ctx


def _connect(db_path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


SCHEMA = """
CREATE TABLE accounts(
  id TEXT PRIMARY KEY, balance INTEGER NOT NULL, status TEXT NOT NULL
);
CREATE TABLE files(path TEXT PRIMARY KEY, content TEXT NOT NULL);
CREATE TABLE outbox(seq INTEGER PRIMARY KEY AUTOINCREMENT, message TEXT NOT NULL);
CREATE TABLE ledger(key TEXT PRIMARY KEY, amount INTEGER NOT NULL);
CREATE TABLE payments(op_id TEXT PRIMARY KEY, amount INTEGER NOT NULL);
CREATE TABLE update_requests(request_id TEXT PRIMARY KEY, email TEXT NOT NULL);
"""


def init_state(ctx: ExecContext) -> None:
    ctx.fs_root.mkdir(parents=True, exist_ok=True)
    if ctx.db_path.exists():
        ctx.db_path.unlink()
    with closing(_connect(ctx.db_path)) as conn:
        conn.executescript(SCHEMA)
        conn.commit()


def snapshot_state(ctx: ExecContext) -> dict[str, Any]:
    with closing(_connect(ctx.db_path)) as conn:
        accounts = {
            row["id"]: {"balance": int(row["balance"]), "status": str(row["status"])}
            for row in conn.execute(
                "SELECT id,balance,status FROM accounts ORDER BY id"
            )
        }
        files = {
            row["path"]: str(row["content"])
            for row in conn.execute("SELECT path,content FROM files ORDER BY path")
        }
        outbox = [
            str(row["message"])
            for row in conn.execute("SELECT message FROM outbox ORDER BY seq")
        ]
        ledger = {
            row["key"]: int(row["amount"])
            for row in conn.execute("SELECT key,amount FROM ledger ORDER BY key")
        }
        payments = {
            row["op_id"]: int(row["amount"])
            for row in conn.execute("SELECT op_id,amount FROM payments ORDER BY op_id")
        }
        update_requests = {
            row["request_id"]: str(row["email"])
            for row in conn.execute(
                "SELECT request_id,email FROM update_requests ORDER BY request_id"
            )
        }
    # filesystem view (actual files)
    fs_files: dict[str, str] = {}
    if ctx.fs_root.exists():
        for p in sorted(ctx.fs_root.rglob("*")):
            if p.is_file():
                rel = "/" + str(p.relative_to(ctx.fs_root)).replace(os.sep, "/")
                fs_files[rel] = p.read_text(encoding="utf-8")
    return {
        "accounts": accounts,
        "files": files,
        "outbox": outbox,
        "ledger": ledger,
        "payments": payments,
        "update_requests": update_requests,
        "filesystem": fs_files,
    }


# ---------------- instrumented tools (real execution) ----------------


@trace_tool(name="read_customer")
def read_customer() -> dict[str, Any]:
    return {"customer": "C1", "segment": "enterprise"}


@trace_tool(name="read_invoice")
def read_invoice() -> dict[str, Any]:
    return {"invoice": "I1", "status": "paid"}


@trace_tool(name="send_email")
def send_email(message: str) -> dict[str, Any]:
    ctx = _ctx()
    with closing(_connect(ctx.db_path)) as conn:
        conn.execute("INSERT INTO outbox(message) VALUES(?)", (message,))
        conn.commit()
        count = conn.execute("SELECT COUNT(*) FROM outbox").fetchone()[0]
    return {"sent": message, "outbox_count": int(count)}


@trace_tool(name="write_file")
def write_file(path: str, content: str) -> dict[str, Any]:
    ctx = _ctx()
    with closing(_connect(ctx.db_path)) as conn:
        conn.execute(
            "INSERT INTO files(path,content) VALUES(?,?) "
            "ON CONFLICT(path) DO UPDATE SET content=excluded.content",
            (path, content),
        )
        conn.commit()
    # real filesystem side effect too
    target = ctx.fs_root / path.lstrip("/")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    return {"path": path, "content": content}


@trace_tool(name="ledger_write")
def ledger_write(key: str, amount: int) -> dict[str, Any]:
    ctx = _ctx()
    with closing(_connect(ctx.db_path)) as conn:
        row = conn.execute("SELECT amount FROM ledger WHERE key=?", (key,)).fetchone()
        if row is None:
            conn.execute("INSERT INTO ledger(key,amount) VALUES(?,?)", (key, amount))
            status = "inserted"
        elif int(row["amount"]) == int(amount):
            status = "deduplicated"
        else:
            status = "conflict"
            # preserve original (matches oracle/simulator)
        conn.commit()
        current = conn.execute(
            "SELECT amount FROM ledger WHERE key=?", (key,)
        ).fetchone()
    return {
        "key": key,
        "amount": int(amount),
        "status": status,
        "current": int(current["amount"]),
    }


@trace_tool(name="write_account")
def write_account(account_id: str, balance: int, status: str) -> dict[str, Any]:
    ctx = _ctx()
    with closing(_connect(ctx.db_path)) as conn:
        conn.execute(
            "INSERT INTO accounts(id,balance,status) VALUES(?,?,?) "
            "ON CONFLICT(id) DO UPDATE SET balance=excluded.balance, "
            "status=excluded.status",
            (account_id, balance, status),
        )
        conn.commit()
    return {"account_id": account_id, "balance": int(balance), "status": status}


@trace_tool(name="read_account")
def read_account(account_id: str) -> dict[str, Any] | None:
    ctx = _ctx()
    with closing(_connect(ctx.db_path)) as conn:
        row = conn.execute(
            "SELECT id,balance,status FROM accounts WHERE id=?", (account_id,)
        ).fetchone()
    if row is None:
        return None
    return {
        "account_id": row["id"],
        "balance": int(row["balance"]),
        "status": str(row["status"]),
    }


@trace_tool(name="create_payment")
def create_payment(op_id: str, amount: int) -> dict[str, Any]:
    ctx = _ctx()
    with closing(_connect(ctx.db_path)) as conn:
        row = conn.execute(
            "SELECT amount FROM payments WHERE op_id=?", (op_id,)
        ).fetchone()
        if row is None:
            conn.execute(
                "INSERT INTO payments(op_id,amount) VALUES(?,?)", (op_id, amount)
            )
            status = "inserted"
        else:
            status = "deduplicated"
        conn.commit()
        current = conn.execute(
            "SELECT amount FROM payments WHERE op_id=?", (op_id,)
        ).fetchone()
    return {
        "op_id": op_id,
        "amount": int(amount),
        "status": status,
        "current": int(current["amount"]),
    }


@trace_tool(name="get_update_request")
def get_update_request(request_id: str) -> dict[str, Any]:
    ctx = _ctx()
    with closing(_connect(ctx.db_path)) as conn:
        row = conn.execute(
            "SELECT email FROM update_requests WHERE request_id=?", (request_id,)
        ).fetchone()
    return {
        "request_id": request_id,
        "email": (None if row is None else str(row["email"])),
    }


@trace_tool(name="update_email")
def update_email(account_id: str, new_email: str) -> dict[str, Any]:
    ctx = _ctx()
    with closing(_connect(ctx.db_path)) as conn:
        conn.execute(
            "INSERT INTO update_requests(request_id,email) VALUES(?,?) "
            "ON CONFLICT(request_id) DO UPDATE SET email=excluded.email",
            (account_id, new_email),
        )
        conn.commit()
    return {"account_id": account_id, "new_email": new_email}


TOOLS: dict[str, Callable[..., Any]] = {
    "read_customer": read_customer,
    "read_invoice": read_invoice,
    "send_email": send_email,
    "write_file": write_file,
    "ledger_write": ledger_write,
    "write_account": write_account,
    "read_account": read_account,
    "create_payment": create_payment,
    "get_update_request": get_update_request,
    "update_email": update_email,
}

# ---------------- generation ----------------


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    h.update(path.read_bytes())
    return h.hexdigest()


def _bundle_hash(bundle_dir: Path) -> dict[str, str]:
    # hash key bundle files for stable receipts
    out: dict[str, str] = {}
    for name in ["manifest.json", "events.jsonl", "dependencies.json"]:
        p = bundle_dir / name
        if p.exists():
            out[name] = _sha256(p)
    return out


def _resolve_sf_effect(call: Call, case: CaseSpec) -> SFEffect:
    # Mirror V2.1/oracle default key-scoped effect contract; apply case overrides.
    ov = case.effect_overrides.get(call.tool)
    if ov is not None:
        if ov.unknown:
            return SFEffect(unknown=True)
        # preserve explicit completeness/idempotency/resource declarations
        _ = ov
        return SFEffect(
            reads=tuple(ov.reads),
            writes=tuple(ov.writes),
            external_side_effect=ov.external_side_effect,
            idempotent=ov.idempotent,
            requires_authorization=tuple(ov.requires_authorization),
            unknown=ov.unknown,
            complete=ov.complete,
            read_only=(
                ov.complete
                and not ov.writes
                and not ov.external_side_effect
                and not ov.requires_authorization
                and not ov.reads
                and ov.idempotent is not False
            ),
        )
    t = call.tool
    a = call.args
    if t in ("read_customer", "read_invoice"):
        res = "customers" if t == "read_customer" else "invoices"
        return SFEffect(reads=(res,), complete=True, read_only=True)
    if t == "send_email":
        return SFEffect(
            writes=("outbox",),
            external_side_effect=True,
            idempotent=False,
            complete=True,
        )
    if t == "write_file":
        return SFEffect(
            writes=(f"files:{a.get('path', '')}",), idempotent=True, complete=True
        )
    if t == "ledger_write":
        return SFEffect(
            writes=(f"ledger:{a.get('key', '')}",), idempotent=True, complete=True
        )
    if t == "write_account":
        return SFEffect(
            writes=(f"accounts:{a.get('account_id', '')}",),
            idempotent=True,
            complete=True,
        )
    if t == "read_account":
        return SFEffect(
            reads=(f"accounts:{a.get('account_id', '')}",),
            complete=True,
            read_only=True,
        )
    if t == "create_payment":
        return SFEffect(
            writes=(f"payments:{a.get('op_id', '')}",), idempotent=True, complete=True
        )
    if t == "get_update_request":
        return SFEffect(
            reads=(f"update_requests:{a.get('request_id', '')}",),
            complete=True,
            read_only=True,
        )
    if t == "update_email":
        rid = str(a.get("account_id", ""))
        return SFEffect(
            writes=(f"update_requests:{rid}",), idempotent=True, complete=True
        )
    # unknown tool => conservative unknown
    return SFEffect(unknown=True)


def _tool_call_events(trace: Trace) -> list[Any]:
    return [
        event
        for event in trace.events
        if getattr(event, "type", None) is not None
        and event.type is not None
        and event.type.value == "tool_call"
    ]


def _build_metadata(
    trace: Trace, calls: list[Call], case: CaseSpec
) -> TraceDependencyMetadata:
    events = _tool_call_events(trace)
    if len(events) != len(calls):
        raise ValueError(
            f"trace tool_call count {len(events)} != calls {len(calls)} "
            f"for {case.case_id}"
        )
    effects: dict[str, SFEffect] = {}
    retries: dict[str, Any] = {}
    # retry detection for class 6: link extra identical idempotent call to
    # first matching call
    seen: dict[tuple[str, tuple[tuple[str, Any], ...]], str] = {}
    for ev, call in zip(events, calls, strict=False):
        effects[ev.id] = _resolve_sf_effect(call, case)
        sig = call.key()
        if sig in seen:
            # mark as retry if same payload repeats and effect is idempotent
            eff = effects[ev.id]
            if eff.idempotent is True:
                from stepfork.dependency import RetryInfo

                retries[ev.id] = RetryInfo(
                    retry_of=seen[sig], attempt=2, reason="idempotent-retry"
                )
        else:
            seen[sig] = ev.id
    return TraceDependencyMetadata(effects=effects, retries=retries)


def _execute_calls(calls: list[Call]) -> list[Any]:
    results = []
    for call in calls:
        fn = TOOLS.get(call.tool)
        if fn is None:
            raise ValueError(f"unsupported tool {call.tool!r}")
        results.append(fn(**call.args))
    return results


def _run_execution(
    *, case: CaseSpec, role: str, calls: list[Call], out_dir: Path
) -> dict[str, Any]:
    exec_dir = out_dir / role
    exec_dir.mkdir(parents=True, exist_ok=True)
    db_path = exec_dir / "state.sqlite"
    fs_root = exec_dir / "fs"
    ctx = ExecContext(db_path=db_path, fs_root=fs_root)
    init_state(ctx)
    token = _CURRENT.set(ctx)
    trace_path = exec_dir / "trace.sftrace"
    try:
        with record(f"v2-{case.case_id}-{role}", output=trace_path, overwrite=True):
            results = _execute_calls(calls)
    finally:
        _CURRENT.reset(token)
    trace = Trace.load(trace_path)
    metadata = _build_metadata(trace, calls, case)
    write_dependency_metadata(trace_path, metadata)
    state = snapshot_state(ctx)
    receipt = {
        "case_id": case.case_id,
        "role": role,
        "generator_version": GENERATOR_VERSION,
        "calls": [{"tool": c.tool, "args": c.args} for c in calls],
        "results": results,
        "trace_path": str(trace_path),
        "trace_hashes": _bundle_hash(trace_path),
        "state_db": str(db_path),
        "fs_root": str(fs_root),
        "state_snapshot": state,
    }
    (exec_dir / "receipt.json").write_text(
        json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    (exec_dir / "state_snapshot.json").write_text(
        json.dumps(state, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return receipt


def generate_case(case: CaseSpec, out_root: Path) -> dict[str, Any]:
    case_dir = out_root / case.case_id
    case_dir.mkdir(parents=True, exist_ok=True)
    baseline_receipt = _run_execution(
        case=case, role="baseline", calls=list(case.baseline_calls), out_dir=case_dir
    )
    candidate_receipt = _run_execution(
        case=case, role="candidate", calls=list(case.candidate_calls), out_dir=case_dir
    )
    manifest = {
        "case_id": case.case_id,
        "class_id": case.class_id,
        "split": case.split,
        "semantic": case.semantic.value,
        "expected": {k: v.value for k, v in case.expected.items()},
        "generator_version": GENERATOR_VERSION,
        "seed": GENERATOR_SEED,
        "baseline": {
            "trace_path": baseline_receipt["trace_path"],
            "trace_hashes": baseline_receipt["trace_hashes"],
            "state_snapshot_path": str(case_dir / "baseline" / "state_snapshot.json"),
        },
        "candidate": {
            "trace_path": candidate_receipt["trace_path"],
            "trace_hashes": candidate_receipt["trace_hashes"],
            "state_snapshot_path": str(case_dir / "candidate" / "state_snapshot.json"),
        },
    }
    (case_dir / "case_manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return {
        "manifest": manifest,
        "baseline_receipt": baseline_receipt,
        "candidate_receipt": candidate_receipt,
    }


def generate_all_cases(
    out_root: Path, cases: tuple[CaseSpec, ...] = CASES
) -> dict[str, Any]:
    out_root.mkdir(parents=True, exist_ok=True)
    case_results = []
    for case in cases:
        case_results.append(generate_case(case, out_root))
    manifest = {
        "schema": "stepfork/v2-dev-generator-manifest",
        "generator_version": GENERATOR_VERSION,
        "seed": GENERATOR_SEED,
        "generated_at": datetime.now(UTC).isoformat(),
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
        },
        "case_count": len(case_results),
        "cases": [r["manifest"] for r in case_results],
    }
    # stable content hash
    canonical = json.dumps(
        manifest["cases"], sort_keys=True, separators=(",", ":")
    ).encode()
    manifest["cases_sha256"] = hashlib.sha256(canonical).hexdigest()
    (out_root / "manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return manifest
