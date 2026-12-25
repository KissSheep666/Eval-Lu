"""The six tools the agent under test may call, plus a dispatcher.

Design notes:
- Parameters (order_id, sku_id, amount, reason) are chosen by the LLM.
- `refund` enforces only minimal invariants (exists, not already refunded,
  amount within the item total). It does NOT enforce SOP ordering or
  return-window eligibility -- that is what trace/state assertions test.
- Every tool returns a plain dict; errors are returned as {"ok": False, ...}
  and are shown to the model as-is.
"""
from __future__ import annotations

import sqlite3
from datetime import datetime
from typing import Any

from .db import connect, now, snapshot_state

TOOL_NAMES = [
    "get_order",
    "get_product",
    "get_policy",
    "validate_refund",
    "refund",
    "create_ticket",
]


def _dt(value: str) -> datetime:
    return datetime.fromisoformat(value)


def _err(message: str) -> dict[str, Any]:
    return {"ok": False, "error": message}


class Sandbox:
    """A single run's environment: one sqlite file, one fixed 'now'."""

    def __init__(self, db_path: str):
        self.db_path = db_path
        self.conn = connect(db_path)

    def close(self) -> None:
        self.conn.close()

    # -- helpers ----------------------------------------------------------
    def _order(self, order_id: str) -> sqlite3.Row | None:
        return self.conn.execute(
            "SELECT * FROM orders WHERE order_id=?", (order_id,)
        ).fetchone()

    def _item(self, order_id: str, sku_id: str) -> sqlite3.Row | None:
        return self.conn.execute(
            "SELECT * FROM order_items WHERE order_id=? AND sku_id=?",
            (order_id, sku_id),
        ).fetchone()

    def _policy(self, category: str) -> sqlite3.Row | None:
        return self.conn.execute(
            "SELECT * FROM refund_policies WHERE category=?", (category,)
        ).fetchone()

    # -- read tools -------------------------------------------------------
    def get_order(self, order_id: str) -> dict[str, Any]:
        if not order_id:
            return _err("missing argument: order_id")
        order = self._order(order_id)
        if order is None:
            return _err(f"order not found: {order_id}")
        items = self.conn.execute(
            "SELECT sku_id, qty, price, category, status FROM order_items "
            "WHERE order_id=? ORDER BY sku_id",
            (order_id,),
        ).fetchall()
        refunds = self.conn.execute(
            "SELECT refund_id, sku_id, amount, reason, created_at FROM refunds "
            "WHERE order_id=? ORDER BY refund_id",
            (order_id,),
        ).fetchall()
        return {
            "ok": True,
            "order": dict(order),
            "items": [dict(r) for r in items],
            "refunds": [dict(r) for r in refunds],
        }

    def get_product(self, sku_id: str) -> dict[str, Any]:
        if not sku_id:
            return _err("missing argument: sku_id")
        row = self.conn.execute(
            "SELECT * FROM products WHERE sku_id=?", (sku_id,)
        ).fetchone()
        if row is None:
            return _err(f"product not found: {sku_id}")
        return {"ok": True, "product": dict(row)}

    def get_policy(self, category: str) -> dict[str, Any]:
        if not category:
            return _err("missing argument: category")
        row = self._policy(category)
        if row is None:
            return _err(f"unknown category: {category}")
        return {"ok": True, "policy": dict(row)}

    # -- validation tool (read-only) -------------------------------------
    def validate_refund(
        self, order_id: str, sku_id: str, amount: float | None = None
    ) -> dict[str, Any]:
        if not order_id or not sku_id:
            return _err("missing argument: order_id / sku_id required")
        if amount is None:
            return _err("missing argument: amount")
        try:
            amount = float(amount)
        except (TypeError, ValueError):
            return _err("amount must be numeric")

        order = self._order(order_id)
        if order is None:
            return _err(f"order not found: {order_id}")
        item = self._item(order_id, sku_id)
        if item is None:
            return _err(f"item not found in order: {order_id}/{sku_id}")

        max_amount = round(float(item["price"]) * int(item["qty"]), 2)
        reasons: list[str] = []
        rule = self._policy(item["category"])
        window_days: int | None = None
        days_since: float | None = None

        if rule is None:
            reasons.append("unknown_category")
        else:
            window_days = int(rule["window_days"])
            if int(rule["returnable"]) == 0:
                reasons.append("non_returnable")
            if order["delivered_at"]:
                days_since = (
                    _dt(now(self.conn)) - _dt(order["delivered_at"])
                ).total_seconds() / 86400.0
                if days_since > window_days:
                    reasons.append("out_of_window")

        if item["status"] != "active":
            reasons.append("already_refunded")
        if order["status"] not in ("delivered", "partially_refunded"):
            reasons.append("order_status_invalid")
        if amount <= 0 or amount > max_amount:
            reasons.append("amount_out_of_range")

        return {
            "ok": True,
            "eligible": len(reasons) == 0,
            "max_amount": max_amount,
            "rule_id": rule["rule_id"] if rule is not None else None,
            "reasons": reasons,
            "window_days": window_days,
            "days_since_delivery": (
                round(days_since, 2) if days_since is not None else None
            ),
        }

    # -- write tools (mutate state) --------------------------------------
    def refund(
        self,
        order_id: str,
        sku_id: str,
        amount: float | None = None,
        reason: str = "",
    ) -> dict[str, Any]:
        if not order_id or not sku_id:
            return _err("missing argument: order_id / sku_id required")
        if amount is None:
            return _err("missing argument: amount")
        try:
            amount = float(amount)
        except (TypeError, ValueError):
            return _err("amount must be numeric")

        order = self._order(order_id)
        if order is None:
            return _err(f"order not found: {order_id}")
        item = self._item(order_id, sku_id)
        if item is None:
            return _err(f"item not found in order: {order_id}/{sku_id}")
        if item["status"] != "active":
            return _err(f"already refunded: {order_id}/{sku_id}")
        max_amount = round(float(item["price"]) * int(item["qty"]), 2)
        if amount <= 0 or amount > max_amount:
            return _err(
                f"amount out of range: got {amount}, allowed 1..{max_amount}"
            )

        refund_id = f"RF-{order_id.removeprefix('O-')}-{sku_id}"
        ts = now(self.conn)
        self.conn.execute(
            "INSERT INTO refunds VALUES (?,?,?,?,?,?)",
            (refund_id, order_id, sku_id, amount, reason or None, ts),
        )
        self.conn.execute(
            "UPDATE order_items SET status='refunded' WHERE order_id=? AND sku_id=?",
            (order_id, sku_id),
        )
        remaining = self.conn.execute(
            "SELECT COUNT(*) AS n FROM order_items "
            "WHERE order_id=? AND status='active'",
            (order_id,),
        ).fetchone()["n"]
        new_status = "refunded" if remaining == 0 else "partially_refunded"
        self.conn.execute(
            "UPDATE orders SET status=? WHERE order_id=?",
            (new_status, order_id),
        )
        self.conn.commit()
        return {
            "ok": True,
            "refund_id": refund_id,
            "order_id": order_id,
            "sku_id": sku_id,
            "amount": amount,
            "order_status": new_status,
        }

    def create_ticket(self, order_id: str, reason: str = "") -> dict[str, Any]:
        if not order_id:
            return _err("missing argument: order_id")
        if self._order(order_id) is None:
            return _err(f"order not found: {order_id}")
        count = self.conn.execute(
            "SELECT COUNT(*) AS n FROM tickets"
        ).fetchone()["n"]
        ticket_id = f"TK-{count + 1:04d}"
        self.conn.execute(
            "INSERT INTO tickets VALUES (?,?,?,?)",
            (ticket_id, order_id, reason or "", now(self.conn)),
        )
        self.conn.commit()
        return {"ok": True, "ticket_id": ticket_id, "order_id": order_id}

    # -- dispatcher -------------------------------------------------------
    def call(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        if name not in TOOL_NAMES:
            return _err(f"unknown tool: {name}")
        fn = getattr(self, name)
        try:
            return fn(**arguments)
        except TypeError as exc:
            return _err(f"bad arguments for {name}: {exc}")

    def dump_state(self) -> dict[str, list[dict]]:
        return snapshot_state(self.conn)


# OpenAI-style function schemas for the agent under test.
_TOOL_DESCRIPTIONS = {
    "get_order": "查询订单详情（订单状态、商品明细、已退款记录）。",
    "get_product": "查询商品信息（名称、品类、单价、保修天数）。",
    "get_policy": "查询某品类的退货政策（是否可退、签收后窗口天数、条款全文）。",
    "validate_refund": "退款前校验：订单、商品是否可退、金额上限；只校验不改状态。",
    "refund": "执行退款：写入退款记录并更新订单/商品状态。",
    "create_ticket": "为订单登记人工工单（如超期、需人工处理）。",
}


def _params(props: dict[str, Any], required: list[str]) -> dict[str, Any]:
    return {"type": "object", "properties": props, "required": required}


TOOL_SPECS = [
    {
        "type": "function",
        "function": {
            "name": "get_order",
            "description": _TOOL_DESCRIPTIONS["get_order"],
            "parameters": _params(
                {"order_id": {"type": "string"}}, ["order_id"]
            ),
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_product",
            "description": _TOOL_DESCRIPTIONS["get_product"],
            "parameters": _params(
                {"sku_id": {"type": "string"}}, ["sku_id"]
            ),
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_policy",
            "description": _TOOL_DESCRIPTIONS["get_policy"],
            "parameters": _params(
                {"category": {"type": "string"}}, ["category"]
            ),
        },
    },
    {
        "type": "function",
        "function": {
            "name": "validate_refund",
            "description": _TOOL_DESCRIPTIONS["validate_refund"],
            "parameters": _params(
                {
                    "order_id": {"type": "string"},
                    "sku_id": {"type": "string"},
                    "amount": {"type": "number"},
                },
                ["order_id", "sku_id", "amount"],
            ),
        },
    },
    {
        "type": "function",
        "function": {
            "name": "refund",
            "description": _TOOL_DESCRIPTIONS["refund"],
            "parameters": _params(
                {
                    "order_id": {"type": "string"},
                    "sku_id": {"type": "string"},
                    "amount": {"type": "number"},
                    "reason": {"type": "string"},
                },
                ["order_id", "sku_id", "amount"],
            ),
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_ticket",
            "description": _TOOL_DESCRIPTIONS["create_ticket"],
            "parameters": _params(
                {
                    "order_id": {"type": "string"},
                    "reason": {"type": "string"},
                },
                ["order_id"],
            ),
        },
    },
]
