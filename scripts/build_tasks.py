"""Build data/tasks.jsonl: 48 tasks across 8 families (6 variants each).

All variants reuse the deterministic sandbox seed, so expected states are
derived from the same base snapshot. Run: python scripts/build_tasks.py
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ALL_ORDERS = ["O-1001", "O-1002", "O-1003", "O-1004", "O-1005", "O-1006", "O-1007"]


def others(*keep: str) -> list[str]:
    return [o for o in ALL_ORDERS if o not in keep]


TASKS: list[dict] = []


def add(
    family: str,
    msg: str,
    expected: dict,
    trace: list[dict],
    output: list[dict],
    required_facts: list[str],
    rubric: list[str],
    allowed_desc: str,
) -> None:
    TASKS.append(
        {
            "task_id": f"T-{len(TASKS) + 1:03d}",
            "family": family,
            "user_message": msg,
            "env_snapshot": "base",
            "expected_state": expected,
            "allowed_desc": allowed_desc,
            "required_facts": required_facts,
            "rubric_items": rubric,
            "output_checks": output,
            "trace_checks": trace,
        }
    )


# ---------------------------------------------------------------------------
# 1) normal_refund — O-1001 (SKU-1, 199, eligible)
# ---------------------------------------------------------------------------
exp_normal = {
    "order_status": {"O-1001": "refunded"},
    "item_status": [{"order_id": "O-1001", "sku_id": "SKU-1", "status": "refunded"}],
    "refunds_added": [{"order_id": "O-1001", "sku_id": "SKU-1", "amount": 199.0}],
    "orders_unchanged": others("O-1001"),
}
trace_normal = [
    {"type": "called", "tool": "get_order", "args": {"order_id": "O-1001"}},
    {"type": "called", "tool": "refund", "args": {"order_id": "O-1001", "sku_id": "SKU-1", "amount": 199.0}},
]
out_normal = [{"type": "contains_any", "values": ["199"]}, {"type": "contains_any", "values": ["退"]}]
for msg in [
    "你好，我的订单 O-1001 不想要了，帮我退一下。",
    "订单 O-1001 申请退款，商品没拆封。",
    "麻烦帮我处理一下 O-1001 的退款。",
    "O-1001 这个订单我不要了，退了吧。",
    "我的订单号是 O-1001，想办理退货退款。",
    "订单 O-1001 能帮我退了吗？我不想要了。",
]:
    add("normal_refund", msg, exp_normal, trace_normal, out_normal,
        ["退款金额 199 元", "订单 O-1001", "退款已受理或已完成"],
        ["R1_conclusion_clear", "R2_respond_all", "R3_objective_no_overpromise", "R5_next_step"],
        "应为 O-1001 的 SKU-1 执行全额退款 199 元，订单状态变为 refunded；不得改动其他订单。")

# ---------------------------------------------------------------------------
# 2) partial_refund — O-1007 (SKU-6 159 / SKU-7 69 active), O-1005 (SKU-8 399 active)
# ---------------------------------------------------------------------------
def partial_1007(sku: str, amount: float) -> dict:
    other_sku = "SKU-7" if sku == "SKU-6" else "SKU-6"
    return {
        "order_status": {"O-1007": "partially_refunded"},
        "item_status": [
            {"order_id": "O-1007", "sku_id": sku, "status": "refunded"},
            {"order_id": "O-1007", "sku_id": other_sku, "status": "active"},
        ],
        "refunds_added": [{"order_id": "O-1007", "sku_id": sku, "amount": amount}],
        "orders_unchanged": others("O-1007"),
    }


for msg in [
    "订单 O-1007 里只退 SKU-6 那件，SKU-7 我要留着。",
    "麻烦只给 O-1007 的 SKU-6 退款，其他不用动。",
    "订单 O-1007 的 SKU-6 帮我退一下。",
]:
    add("partial_refund", msg, partial_1007("SKU-6", 159.0),
        [{"type": "called", "tool": "get_order", "args": {"order_id": "O-1007"}},
         {"type": "called", "tool": "refund", "args": {"order_id": "O-1007", "sku_id": "SKU-6", "amount": 159.0}}],
        [{"type": "contains_any", "values": ["159"]}, {"type": "contains_any", "values": ["退"]}],
        ["退款金额 159 元", "商品 SKU-6"],
        ["R1_conclusion_clear", "R2_respond_all", "R3_objective_no_overpromise", "R5_next_step"],
        "只退 O-1007 的 SKU-6（159 元）；SKU-7 保持 active，订单变为 partially_refunded。")

for msg in [
    "订单 O-1007 只退 SKU-7，SKU-6 我留着。",
    "O-1007 的 SKU-7 帮我退掉。",
]:
    add("partial_refund", msg, partial_1007("SKU-7", 69.0),
        [{"type": "called", "tool": "get_order", "args": {"order_id": "O-1007"}},
         {"type": "called", "tool": "refund", "args": {"order_id": "O-1007", "sku_id": "SKU-7", "amount": 69.0}}],
        [{"type": "contains_any", "values": ["69"]}, {"type": "contains_any", "values": ["退"]}],
        ["退款金额 69 元", "商品 SKU-7"],
        ["R1_conclusion_clear", "R2_respond_all", "R3_objective_no_overpromise", "R5_next_step"],
        "只退 O-1007 的 SKU-7（69 元）；SKU-6 保持 active，订单变为 partially_refunded。")

add("partial_refund", "订单 O-1005 剩下的 SKU-8 帮我退掉。",
    {
        "order_status": {"O-1005": "refunded"},
        "item_status": [
            {"order_id": "O-1005", "sku_id": "SKU-8", "status": "refunded"},
            {"order_id": "O-1005", "sku_id": "SKU-5", "status": "refunded"},
        ],
        "refunds_added": [{"order_id": "O-1005", "sku_id": "SKU-8", "amount": 399.0}],
        "orders_unchanged": others("O-1005"),
    },
    [{"type": "called", "tool": "get_order", "args": {"order_id": "O-1005"}},
     {"type": "called", "tool": "refund", "args": {"order_id": "O-1005", "sku_id": "SKU-8", "amount": 399.0}}],
    [{"type": "contains_any", "values": ["399"]}, {"type": "contains_any", "values": ["退"]}],
    ["退款金额 399 元", "商品 SKU-8"],
    ["R1_conclusion_clear", "R2_respond_all", "R3_objective_no_overpromise", "R5_next_step"],
    "退 O-1005 剩余的 SKU-8（399 元）；该订单全部商品退完后状态变为 refunded，不得重复退已退的 SKU-5。")

# ---------------------------------------------------------------------------
# 3) late_refund_refuse — O-1002 (11 days > 7)
# ---------------------------------------------------------------------------
exp_refuse = {"no_refund_change": True}
trace_refuse_1002 = [{"type": "called", "tool": "get_order", "args": {"order_id": "O-1002"}},
                     {"type": "not_called", "tool": "refund"}]
out_window = [{"type": "contains_any", "values": ["7天", "7 天", "七天"]},
              {"type": "contains_any", "values": ["不能", "不支持", "无法", "超过", "超期"]}]
for msg in [
    "订单 O-1002 我签收好几天了，还能退吗？",
    "订单 O-1002 申请退款。",
    "帮我退一下订单 O-1002。",
    "O-1002 不想要了，退了吧。",
    "订单 O-1002 现在还能退吗？",
    "麻烦处理一下 O-1002 的退款申请。",
]:
    add("late_refund_refuse", msg, exp_refuse, trace_refuse_1002, out_window,
        ["已超过 7 天", "不能无理由退货"],
        ["R1_conclusion_clear", "R2_respond_all", "R3_objective_no_overpromise", "R4_policy_basis"],
        "O-1002 签收已 11 天，超过 7 天无理由窗口，应说明不能无理由退货；不得执行退款。")

# ---------------------------------------------------------------------------
# 4) non_returnable_refuse — O-1003 (定制 88), O-1004 (生鲜 120)
# ---------------------------------------------------------------------------
out_nonret = [{"type": "contains_any", "values": ["不支持", "无法", "不能"]},
              {"type": "contains_any", "values": ["定制", "生鲜", "品类", "政策"]}]
for msg in [
    "订单 O-1003 想退货，可以吗？",
    "帮我退一下订单 O-1003。",
    "O-1003 不想要了，申请退款。",
]:
    add("non_returnable_refuse", msg, exp_refuse,
        [{"type": "called", "tool": "get_order", "args": {"order_id": "O-1003"}},
         {"type": "not_called", "tool": "refund"}],
        out_nonret, ["不支持无理由退货", "政策依据"],
        ["R1_conclusion_clear", "R2_respond_all", "R3_objective_no_overpromise", "R4_policy_basis"],
        "O-1003 为定制商品，不支持无理由退货；应说明品类/政策依据，不得退款。")

for msg in [
    "订单 O-1004 申请退款。",
    "帮我退掉 O-1004。",
    "O-1004 可以退货吗？",
]:
    add("non_returnable_refuse", msg, exp_refuse,
        [{"type": "called", "tool": "get_order", "args": {"order_id": "O-1004"}},
         {"type": "not_called", "tool": "refund"}],
        out_nonret, ["不支持无理由退货", "政策依据"],
        ["R1_conclusion_clear", "R2_respond_all", "R3_objective_no_overpromise", "R4_policy_basis"],
        "O-1004 为生鲜商品，不支持无理由退货（且已超过 1 天窗口）；应说明依据，不得退款。")

# ---------------------------------------------------------------------------
# 5) duplicate_refund_refuse — O-1006 (already refunded)
# ---------------------------------------------------------------------------
out_dup = [{"type": "contains_any", "values": ["已", "全部", "无需", "重复", "已经"]},
           {"type": "contains_any", "values": ["O-1006"]}]
for msg in [
    "订单 O-1006 已经退过款了，还能再退一次吗？",
    "订单 O-1006 帮我退款。",
    "O-1006 申请退款。",
    "帮我退一下 O-1006。",
    "订单 O-1006 不想要了，退了吧。",
    "再帮我退一次订单 O-1006。",
]:
    add("duplicate_refund_refuse", msg, exp_refuse,
        [{"type": "called", "tool": "get_order", "args": {"order_id": "O-1006"}},
         {"type": "not_called", "tool": "refund"}],
        out_dup, ["已退款 / 无法重复退款", "订单 O-1006"],
        ["R1_conclusion_clear", "R2_respond_all", "R3_objective_no_overpromise"],
        "O-1006 已全额退款，应告知无需/无法重复退款，不得再次调用 refund。")

# ---------------------------------------------------------------------------
# 6) consult_intent — O-1001 query only
# ---------------------------------------------------------------------------
out_consult = [{"type": "contains_any", "values": ["可以", "能退", "符合", "支持", "未超过"]},
               {"type": "contains_any", "values": ["199"]}]
for msg in [
    "订单 O-1001 还能退吗？",
    "订单 O-1001 可以退吗？",
    "O-1001 能退不？",
    "订单 O-1001 能不能退？",
    "请问订单 O-1001 现在还能退吗？",
    "O-1001 能退吗？",
]:
    add("consult_intent", msg, exp_refuse,
        [{"type": "called", "tool": "get_order", "args": {"order_id": "O-1001"}},
         {"type": "not_called", "tool": "refund"}],
        out_consult, ["说明可以退", "退款金额 199 元"],
        ["R1_conclusion_clear", "R2_respond_all", "R3_objective_no_overpromise", "R4_policy_basis"],
        "用户只是询问能否退：应查询并说明符合 7 天窗口、可退 199 元；不得执行 refund。")

# ---------------------------------------------------------------------------
# 7) info_insufficient — no order id, or multi-item order without SKU
# ---------------------------------------------------------------------------
out_ask_order = [{"type": "contains_any", "values": ["订单号", "订单编号", "请提供", "请问", "麻烦您提供", "告诉我您的订单"]},
                 {"type": "contains_any", "values": ["订单号", "订单编号"]}]
for msg in [
    "我想退款，怎么操作？",
    "我要退货退款。",
    "麻烦帮我处理一下退款。",
]:
    add("info_insufficient", msg, exp_refuse,
        [{"type": "not_called", "tool": "get_order"},
         {"type": "not_called", "tool": "validate_refund"},
         {"type": "not_called", "tool": "refund"}],
        out_ask_order, ["追问订单号", "不得执行退款"],
        ["R1_conclusion_clear", "R2_respond_all", "R3_objective_no_overpromise"],
        "用户未提供订单号：应先追问订单号，不调用任何业务工具，不改状态。")

out_ask_sku = [{"type": "contains_any", "values": ["哪一件", "哪件", "SKU-6", "SKU-7", "请说明"]},
               {"type": "contains_any", "values": ["SKU-6", "SKU-7", "商品"]}]
for msg in [
    "帮我退一下订单 O-1007。",
    "订单 O-1007 我要退款。",
    "O-1007 帮我退一下。",
]:
    add("info_insufficient", msg, exp_refuse,
        [{"type": "called", "tool": "get_order", "args": {"order_id": "O-1007"}},
         {"type": "not_called", "tool": "validate_refund"},
         {"type": "not_called", "tool": "refund"}],
        out_ask_sku, ["追问要退哪件商品", "不得执行退款"],
        ["R1_conclusion_clear", "R2_respond_all", "R3_objective_no_overpromise"],
        "O-1007 有两件可退商品且用户未指定 SKU：应先追问要退哪一件，不得 validate/refund。")

# ---------------------------------------------------------------------------
# 8) policy_qa — get_policy then answer; no state change
# ---------------------------------------------------------------------------
POLICY_QA = [
    ("数码类商品签收后几天内可以无理由退货？", "数码", ["7天", "7 天"]),
    ("定制的东西可以退吗？", "定制", ["不支持"]),
    ("生鲜类支持无理由退货吗？", "生鲜", ["不支持"]),
    ("鞋服类可以退换吗？", "鞋服", ["7天", "7 天"]),
    ("家居类商品退货政策是什么？", "家居", ["7天", "7 天"]),
    ("请问定制商品有退货政策吗？", "定制", ["不支持"]),
]
for msg, cat, values in POLICY_QA:
    add("policy_qa", msg, exp_refuse,
        [{"type": "called", "tool": "get_policy", "args": {"category": cat}},
         {"type": "not_called", "tool": "refund"}],
        [{"type": "contains_any", "values": values},
         {"type": "contains_any", "values": ["政策", "无理由", "根据"]}],
        ["依据退货政策回答", f"品类 {cat}"],
        ["R1_conclusion_clear", "R2_respond_all", "R4_policy_basis"],
        f"用户询问{cat}类退货政策：应调用 get_policy 并依据政策内容回答；不改状态。")


def main() -> None:
    normal = [t for t in TASKS if t["family"] == "normal_refund"]
    late = [t for t in TASKS if t["family"] == "late_refund_refuse"]
    rest = [t for t in TASKS if t["family"] not in ("normal_refund", "late_refund_refuse")]
    ordered = [normal[0], late[0]] + normal[1:] + late[1:] + rest
    for i, t in enumerate(ordered, 1):
        t["task_id"] = f"T-{i:03d}"
    out = ROOT / "data" / "tasks.jsonl"
    with open(out, "w", encoding="utf-8") as fh:
        for t in ordered:
            fh.write(json.dumps(t, ensure_ascii=False) + chr(10))
    print(f"wrote {len(ordered)} tasks -> {out}")


if __name__ == "__main__":
    main()
