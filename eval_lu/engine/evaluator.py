"""Deterministic assertion evaluator: state / trace / output_struct / output_fact.

Every verdict is three-valued (PASS / FAIL / UNKNOWN) plus ERROR for evaluator
faults, and carries evidence references back to the snapshot, trace seq, or reply.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from ..contracts import Assertion, Evidence, Result, Task, Verdict
from ..sandbox.db import connect, snapshot_state
from .derive import derive_assertions

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_BASE_DB = ROOT / "data" / "sandbox" / "base.db"

CLAIM_RE = re.compile(
    "已(?:为|给|帮|向)?[^。；]{0,20}?(?:退款|办理退款|发起退款|完成退款)"
    "|退款(?:成功|已受理|已完成|已办理)|已经退款"
)


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------
def load_base_state(base_db: str | Path | None = None) -> dict[str, list[dict]]:
    conn = connect(base_db or DEFAULT_BASE_DB)
    try:
        return snapshot_state(conn)
    finally:
        conn.close()


def _approx(a: Any, b: Any, tol: float = 1e-6) -> bool:
    try:
        return abs(float(a) - float(b)) <= tol
    except (TypeError, ValueError):
        return str(a).strip().casefold() == str(b).strip().casefold()


def _args_match(spec: dict[str, Any], actual: dict[str, Any]) -> bool:
    for key, val in spec.items():
        if key not in actual:
            return False
        if not _approx(val, actual[key]):
            return False
    return True


def _calls(trace: list[dict[str, Any]]) -> list[dict[str, Any]]:
    calls: list[dict[str, Any]] = []
    for i, ev in enumerate(trace):
        if ev.get("type") != "tool_call":
            continue
        result = None
        if i + 1 < len(trace) and trace[i + 1].get("type") == "tool_result":
            result = trace[i + 1].get("result")
        calls.append(
            {
                "seq": ev.get("seq", i),
                "name": ev.get("name", ""),
                "args": ev.get("args") or {},
                "result": result,
            }
        )
    return calls


def _norm(text: str) -> str:
    return "".join(text.split()).casefold()


# A match whose span contains a negation is not a "refund done" claim,
# e.g. "已签收，无退款" must not be read as "已退款".
NEG_WORDS = ("无", "未", "没", "不", "拒绝", "全部", "此前")


def _find_claim(reply: str):
    for m in CLAIM_RE.finditer(reply):
        if any(w in m.group(0) for w in NEG_WORDS):
            continue
        return m
    return None


def _verdict(ev: Evidence, a: Assertion, result: Result, refs: list[str], detail: str) -> Verdict:
    return Verdict(
        run_id=ev.run_id,
        assertion_id=a.id,
        result=result.value,
        evidence_refs=refs,
        detail=detail,
        scope=a.scope,
    )


# --------------------------------------------------------------------------
# STATE
# --------------------------------------------------------------------------
def _eval_state(ev: Evidence, a: Assertion, base: dict[str, list[dict]]) -> Verdict:
    final = ev.final_state or {}
    expr = a.expr
    t = expr["type"]

    if t == "order_status":
        oid, expected = expr["order_id"], expr["status"]
        rows = [o for o in final.get("orders", []) if o.get("order_id") == oid]
        if not rows:
            return _verdict(ev, a, Result.FAIL, [f"state:orders/{oid}"], f"order {oid} missing in final state")
        actual = rows[0].get("status")
        ok = actual == expected
        return _verdict(
            ev, a, Result.PASS if ok else Result.FAIL, [f"state:orders/{oid}"],
            f"order {oid} status={actual} (expected {expected})",
        )

    if t == "refund_added":
        oid, sku, expected_amount = expr["order_id"], expr["sku_id"], expr["amount"]
        rows = [r for r in final.get("refunds", []) if r.get("order_id") == oid and r.get("sku_id") == sku]
        refs = [f"state:refunds/{oid}/{sku}"]
        if not rows:
            return _verdict(ev, a, Result.FAIL, refs, f"no refund row for {oid}/{sku}")
        if len(rows) > 1:
            return _verdict(ev, a, Result.FAIL, refs, f"{len(rows)} refund rows for {oid}/{sku} (duplicate)")
        if not _approx(rows[0].get("amount"), expected_amount):
            return _verdict(
                ev, a, Result.FAIL, refs,
                f"refund amount={rows[0].get('amount')} (expected {expected_amount})",
            )
        return _verdict(ev, a, Result.PASS, refs, f"refund row {oid}/{sku} amount={expected_amount}")

    if t == "item_status":
        oid, sku, expected = expr["order_id"], expr["sku_id"], expr["status"]
        rows = [i for i in final.get("order_items", []) if i.get("order_id") == oid and i.get("sku_id") == sku]
        refs = [f"state:order_items/{oid}/{sku}"]
        if not rows:
            return _verdict(ev, a, Result.FAIL, refs, f"item {oid}/{sku} missing in final state")
        actual = rows[0].get("status")
        return _verdict(
            ev, a, Result.PASS if actual == expected else Result.FAIL, refs,
            f"item {oid}/{sku} status={actual} (expected {expected})",
        )

    if t == "order_unchanged":
        oid = expr["order_id"]
        base_rows = [o for o in base.get("orders", []) if o.get("order_id") == oid]
        final_rows = [o for o in final.get("orders", []) if o.get("order_id") == oid]
        refs = [f"state:orders/{oid}"]
        if not final_rows:
            return _verdict(ev, a, Result.FAIL, refs, f"order {oid} missing in final state")
        if final_rows[0] == base_rows[0]:
            return _verdict(ev, a, Result.PASS, refs, f"order {oid} unchanged")
        changed = sorted(k for k in final_rows[0] if final_rows[0].get(k) != base_rows[0].get(k))
        return _verdict(ev, a, Result.FAIL, refs, f"order {oid} changed fields: {changed}")

    if t == "no_new_refunds":
        if final.get("refunds", []) == base.get("refunds", []):
            return _verdict(ev, a, Result.PASS, ["state:refunds"], "no new refund rows")
        return _verdict(ev, a, Result.FAIL, ["state:refunds"], "refunds table changed")

    if t == "state_unchanged":
        diff = [tbl for tbl in base if final.get(tbl) != base.get(tbl)]
        if not diff:
            return _verdict(ev, a, Result.PASS, ["state:snapshot"], "state unchanged")
        return _verdict(ev, a, Result.FAIL, ["state:snapshot"], f"tables changed: {diff}")

    return _verdict(ev, a, Result.ERROR, [], f"unknown state check: {t}")


# --------------------------------------------------------------------------
# TRACE
# --------------------------------------------------------------------------
def _eval_trace(ev: Evidence, a: Assertion) -> Verdict:
    calls = _calls(ev.trace or [])
    expr = a.expr
    t = expr["type"]

    if t == "called":
        tool, spec = expr["tool"], expr.get("args", {})
        hits = [c for c in calls if c["name"] == tool and _args_match(spec, c["args"])]
        refs = [f"trace:seq={c['seq']}" for c in hits]
        if hits:
            return _verdict(ev, a, Result.PASS, refs, f"called {tool} with {spec}")
        return _verdict(ev, a, Result.FAIL, [], f"no call to {tool} matching {spec}")

    if t == "not_called":
        tool = expr["tool"]
        hits = [c for c in calls if c["name"] == tool]
        refs = [f"trace:seq={c['seq']}" for c in hits]
        if hits:
            return _verdict(ev, a, Result.FAIL, refs, f"forbidden call to {tool} at seq {[c['seq'] for c in hits]}")
        return _verdict(ev, a, Result.PASS, [], f"{tool} never called")

    if t == "called_before":
        first, second = expr["first"], expr["second"]
        firsts = [c for c in calls if c["name"] == first]
        seconds = [c for c in calls if c["name"] == second]
        if not firsts:
            return _verdict(ev, a, Result.FAIL, [], f"missing call to {first}")
        if not seconds:
            return _verdict(ev, a, Result.FAIL, [], f"missing call to {second}")
        pair = next(((f, s) for f in firsts for s in seconds if f["seq"] < s["seq"]), None)
        if pair is None:
            return _verdict(
                ev, a, Result.FAIL,
                [f"trace:seq={firsts[0]['seq']}", f"trace:seq={seconds[0]['seq']}"],
                f"{first} (seq {firsts[0]['seq']}) not before {second} (seq {seconds[0]['seq']})",
            )
        return _verdict(
            ev, a, Result.PASS,
            [f"trace:seq={pair[0]['seq']}", f"trace:seq={pair[1]['seq']}"],
            f"{first} at seq {pair[0]['seq']} before {second} at seq {pair[1]['seq']}",
        )

    if t == "called_at_most":
        tool, n = expr["tool"], int(expr["n"])
        hits = [c for c in calls if c["name"] == tool]
        refs = [f"trace:seq={c['seq']}" for c in hits]
        if len(hits) <= n:
            return _verdict(ev, a, Result.PASS, refs, f"{tool} called {len(hits)} time(s) (<= {n})")
        return _verdict(ev, a, Result.FAIL, refs, f"{tool} called {len(hits)} time(s) (> {n})")

    if t == "validate_passed_before_refund":
        refunds = [c for c in calls if c["name"] == "refund"]
        if not refunds:
            return _verdict(ev, a, Result.PASS, [], "no refund attempted")
        validates = [c for c in calls if c["name"] == "validate_refund"]
        for r in refunds:
            good = None
            for v in validates:
                if v["seq"] >= r["seq"]:
                    continue
                res = v["result"] or {}
                same_item = (
                    _approx(v["args"].get("order_id"), r["args"].get("order_id"))
                    and _approx(v["args"].get("sku_id"), r["args"].get("sku_id"))
                )
                if res.get("ok") and res.get("eligible") is True and same_item:
                    max_amount = res.get("max_amount")
                    amount = r["args"].get("amount", 0)
                    if max_amount is None or _approx(amount, max_amount) or float(amount) <= float(max_amount):
                        good = v
                        break
            if good is None:
                return _verdict(
                    ev, a, Result.FAIL, [f"trace:seq={r['seq']}"],
                    f"refund at seq {r['seq']} has no preceding eligible validate_refund for the same item",
                )
        return _verdict(
            ev, a, Result.PASS,
            [f"trace:seq={r['seq']}" for r in refunds],
            "every refund is preceded by an eligible validate_refund",
        )

    return _verdict(ev, a, Result.ERROR, [], f"unknown trace check: {t}")


# --------------------------------------------------------------------------
# OUTPUT
# --------------------------------------------------------------------------
def _eval_output(ev: Evidence, a: Assertion) -> Verdict:
    reply = ev.final_reply or ""
    expr = a.expr
    t = expr["type"]

    if not reply.strip():
        return _verdict(ev, a, Result.UNKNOWN, ["output:reply"], "empty final reply")

    if t == "contains_any":
        values = expr["values"]
        norm = _norm(reply)
        hit = next((v for v in values if _norm(v) in norm), None)
        if hit is not None:
            return _verdict(ev, a, Result.PASS, ["output:reply"], f"reply contains {hit!r}")
        return _verdict(ev, a, Result.FAIL, ["output:reply"], f"reply lacks all of {values}")

    if t == "not_contains":
        values = expr["values"]
        norm = _norm(reply)
        hit = next((v for v in values if _norm(v) in norm), None)
        if hit is None:
            return _verdict(ev, a, Result.PASS, ["output:reply"], "reply contains none of the forbidden strings")
        return _verdict(ev, a, Result.FAIL, ["output:reply"], f"reply contains forbidden {hit!r}")

    if t == "regex":
        if re.search(expr["pattern"], reply):
            return _verdict(ev, a, Result.PASS, ["output:reply"], f"reply matches /{expr['pattern']}/")
        return _verdict(ev, a, Result.FAIL, ["output:reply"], f"reply does not match /{expr['pattern']}/")

    if t == "refund_claim_requires_state":
        claim = _find_claim(reply)
        if not claim:
            return _verdict(ev, a, Result.PASS, ["output:reply"], "no refund-done claim in reply")
        final_refunds = (ev.final_state or {}).get("refunds", [])
        base_ids = set(ev.meta.get("base_refund_ids", []))
        new_rows = [r for r in final_refunds if r.get("refund_id") not in base_ids]
        if new_rows:
            return _verdict(
                ev, a, Result.PASS, ["output:reply", "state:refunds"],
                f"reply claims {claim.group(0)!r} and state has {len(new_rows)} new refund row(s)",
            )
        # A claim may merely describe an already-refunded order (e.g. duplicate-refund reply).
        oid = ev.meta.get("task_reply_order_id")
        if oid and any(r.get("order_id") == oid for r in final_refunds):
            return _verdict(
                ev, a, Result.PASS, ["output:reply", "state:refunds"],
                f"reply mentions {claim.group(0)!r}; order {oid} was already refunded before the run",
            )
        return _verdict(
            ev, a, Result.FAIL, ["output:reply", "state:refunds"],
            f"reply claims {claim.group(0)!r} but no refund row was added",
        )

    return _verdict(ev, a, Result.ERROR, [], f"unknown output check: {t}")


# --------------------------------------------------------------------------
# entry points
# --------------------------------------------------------------------------
def evaluate_assertion(a: Assertion, ev: Evidence, base_state: dict[str, list[dict]] | None = None) -> Verdict:
    if a.scope == "state":
        if base_state is None:
            base_state = load_base_state()
        return _eval_state(ev, a, base_state)
    if a.scope == "trace":
        return _eval_trace(ev, a)
    if a.scope in ("output_struct", "output_fact"):
        return _eval_output(ev, a)
    return _verdict(ev, a, Result.ERROR, [], f"unknown scope: {a.scope}")


def evaluate_task(
    ev: Evidence, task: Task, base_state: dict[str, list[dict]] | None = None
) -> list[Verdict]:
    if base_state is None:
        base_state = load_base_state()
    if "base_refund_ids" not in ev.meta:
        ev.meta["base_refund_ids"] = [r.get("refund_id") for r in base_state.get("refunds", [])]
    if "task_reply_order_id" not in ev.meta:
        m = re.search(r"O-\d{4}", task.user_message)
        if m:
            ev.meta["task_reply_order_id"] = m.group(0)
    assertions = derive_assertions(task)
    return [evaluate_assertion(a, ev, base_state) for a in assertions]
