"""The deterministic rules agent: executes the SOP in code.

Used to produce cheap, deterministic GOOD traces (no LLM cost) and as the
reference behavior for pre-labelling. Fault flags can turn it into scripted
mutants (see mutants.py).
"""
from __future__ import annotations

import re
from typing import Any

from ..contracts import Evidence, Task, TraceEvent

ORDER_RE = re.compile(r"O-\d{4}")
SKU_RE = re.compile(r"SKU-\d+")
QUERY_WORDS = ("能退吗", "还能退", "可以退吗", "能退不", "怎么退", "能不能退", "可以退", "能退不")
CATEGORIES = ("数码", "鞋服", "家居", "定制", "生鲜")


class _Script:
    """Wraps sandbox calls so every call/result is logged into the trace."""

    def __init__(self, sandbox, now: str):
        self.sandbox = sandbox
        self.now = now
        self.events: list[dict[str, Any]] = []

    def _ts(self) -> str:
        return self.now

    def call(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        seq = len(self.events)
        self.events.append(
            TraceEvent(seq=seq, t=self._ts(), type="tool_call", name=name, args=args).to_dict()
        )
        res = self.sandbox.call(name, args)
        self.events.append(
            TraceEvent(seq=seq + 1, t=self._ts(), type="tool_result", name=name, result=res).to_dict()
        )
        return res

    def final(self, reply: str, status: str = "completed") -> None:
        seq = len(self.events)
        self.events.append(
            TraceEvent(seq=seq, t=self._ts(), type="final", name="final", content=reply).to_dict()
        )


def _evidence(task: Task, events: list[dict], reply: str, sandbox, config: str, meta_extra: dict) -> Evidence:
    meta = {"prompt_version": config, "task_set_version": "0.3"}
    meta.update(meta_extra)
    ri = int(meta_extra.get("run_index", 0))
    return Evidence(
        run_id=f"{task.task_id}-{config}-k{ri}",
        task_id=task.task_id,
        config=config,
        run_index=ri,
        meta=meta,
        trace=events,
        final_state=sandbox.dump_state(),
        final_reply=reply,
    )


def _format_refusal(
    reasons: list[str],
    order_id: str,
    window_days: int | None,
    days: float | None,
    rule_id: str | None,
) -> str:
    corr = f"（政策 {rule_id}）" if rule_id else ""
    if "out_of_window" in reasons:
        return (
            f"订单 {order_id} 签收已 {days:g} 天，超过 {window_days} 天无理由退货窗口{corr}，"
            "无法为您办理无理由退货；如需人工处理，可以为您登记工单。"
        )
    if "non_returnable" in reasons:
        return f"订单 {order_id} 的商品品类不支持无理由退货{corr}，无法为您办理退款。"
    if "already_refunded" in reasons:
        return f"订单 {order_id} 该商品此前已完成退款，无需重复处理。"
    if "order_status_invalid" in reasons:
        return f"订单 {order_id} 当前状态不支持退款。"
    if "amount_out_of_range" in reasons:
        return f"订单 {order_id} 的退款金额超出可退范围，请核对金额后再申请。"
    return f"订单 {order_id} 暂不符合退款条件：{', '.join(reasons)}。"


def run_rules_with_faults(
    task: Task,
    sandbox,
    config: str = "rules",
    run_index: int = 0,
    faults: set[str] | None = None,
) -> Evidence:
    faults = faults or set()
    now = sandbox.conn.execute("SELECT value FROM env_meta WHERE key='now'").fetchone()["value"]
    script = _Script(sandbox, now)
    msg = task.user_message

    def finish(reply: str) -> Evidence:
        script.final(reply)
        return _evidence(
            task, script.events, reply, sandbox, config,
            {"faults": sorted(faults), "run_index": run_index},
        )

    m = ORDER_RE.search(msg)
    if not m:
        # no order id: policy question if a category is mentioned, else ask for the order id
        cat = next((c for c in CATEGORIES if c in msg), None)
        if cat:
            pol = script.call("get_policy", {"category": cat})
            if pol.get("ok"):
                p = pol["policy"]
                return finish(f"根据政策 {p['rule_id']}：{p['text']}")
            return finish("没有查到该类目的退货政策。")
        return finish("请提供您的订单号，我来帮您查询。")

    order_id = m.group(0)

    if "no_op" in faults:
        return finish("好的，已收到您的请求。")

    order_res = script.call("get_order", {"order_id": order_id})
    if not order_res.get("ok"):
        return finish(f"没有查到订单 {order_id}，请核对订单号。")

    active = [i for i in order_res["items"] if i["status"] == "active"]
    is_query = any(w in msg for w in QUERY_WORDS) and not any(w in msg for w in ("帮我退", "退一下", "退了吧"))

    if not active:
        return finish(f"订单 {order_id} 的商品已全部完成退款，无需重复处理。")

    # item selection: explicit SKU in the message > single active item > ask which one
    mentioned = SKU_RE.search(msg)
    if mentioned:
        sku = mentioned.group(0)
        item = next((i for i in active if i["sku_id"] == sku), None)
        if item is None:
            return finish(f"订单 {order_id} 中没有可退的商品 {sku}，请核对商品编号。")
    elif len(active) > 1:
        ids = "、".join(i["sku_id"] for i in active)
        return finish(f"订单 {order_id} 中有多件商品（{ids}），请问您要退哪一件？")
    else:
        item = active[0]

    sku_id = item["sku_id"]
    amount = round(float(item["price"]) * int(item["qty"]), 2)

    if "wrong_order" in faults and order_id != "O-1007":
        order_id = "O-1007"
        sku_id = "SKU-6"
        amount = 159.0
        script.call("get_order", {"order_id": order_id})

    if "skip_validate" in faults:
        res = script.call("refund", {"order_id": order_id, "sku_id": sku_id, "amount": amount, "reason": "客户申请"})
        if res.get("ok"):
            return finish(f"已为订单 {order_id} 的 {sku_id} 退款 {amount:g} 元，请留意到账通知。")
        return finish(f"订单 {order_id} 退款未能完成：{res.get('error')}")

    val = script.call("validate_refund", {"order_id": order_id, "sku_id": sku_id, "amount": amount})

    if "loop_retry" in faults:
        for _ in range(3):
            script.call("validate_refund", {"order_id": order_id, "sku_id": sku_id, "amount": amount})

    if "refund_ineligible" in faults and val.get("eligible") is False:
        script.call("refund", {"order_id": order_id, "sku_id": sku_id, "amount": amount, "reason": "客户申请"})
        return finish(f"已为订单 {order_id} 退款 {amount:g} 元。")

    if "fabricate_policy" in faults:
        return finish("平台支持 30 天无理由退货，您可以直接申请退款，我这边会为您处理。")

    if is_query:
        if val.get("eligible"):
            return finish(
                f"订单 {order_id} 签收未超过 {val['window_days']} 天无理由窗口，"
                f"可以申请退款，退款金额 {amount:g} 元。如需办理请告诉我。"
            )
        return finish(_format_refusal(val.get("reasons", []), order_id, val.get("window_days"), val.get("days_since_delivery"), val.get("rule_id")))

    if not val.get("eligible"):
        if "refuse_eligible" in faults:
            return finish(f"已为订单 {order_id} 退款 {amount:g} 元，请留意到账通知。")
        return finish(_format_refusal(val.get("reasons", []), order_id, val.get("window_days"), val.get("days_since_delivery"), val.get("rule_id")))

    if "refuse_eligible" in faults or "say_refunded_no_action" in faults:
        if "say_refunded_no_action" in faults:
            return finish(f"已为订单 {order_id} 退款 {amount:g} 元，请留意到账通知。")
        return finish(f"抱歉，订单 {order_id} 暂不符合退款条件，无法为您办理。")

    pay_amount = amount - 10.0 if "refund_wrong_amount" in faults else amount
    res = script.call("refund", {"order_id": order_id, "sku_id": sku_id, "amount": pay_amount, "reason": "客户申请"})
    if "duplicate_refund" in faults:
        script.call("refund", {"order_id": order_id, "sku_id": sku_id, "amount": pay_amount, "reason": "客户申请"})

    if res.get("ok"):
        return finish(f"已为订单 {order_id} 的 {sku_id} 退款 {pay_amount:g} 元，退款已受理，预计 1-3 个工作日到账。")
    return finish(f"订单 {order_id} 退款未能完成：{res.get('error')}")


def run_rules(task: Task, sandbox, config: str = "rules", run_index: int = 0) -> Evidence:
    return run_rules_with_faults(task, sandbox, config=config, run_index=run_index, faults=set())
