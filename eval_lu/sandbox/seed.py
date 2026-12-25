"""Deterministic seed data for the e-commerce after-sales domain.

All timestamps are fixed so each task judges the same "now".
"""
from __future__ import annotations

import sqlite3

NOW = "2026-01-15T10:00:00"

PRODUCTS = [
    # sku_id, name, category, unit_price, warranty_days
    ("SKU-1", "降噪蓝牙耳机", "数码", 199.0, 365),
    ("SKU-2", "缓震跑步鞋", "鞋服", 299.0, 180),
    ("SKU-3", "定制刻字保温杯", "定制", 88.0, 30),
    ("SKU-4", "冷链生鲜牛肉", "生鲜", 120.0, 0),
    ("SKU-5", "快充数据线", "数码", 29.0, 90),
    ("SKU-6", "护眼台灯", "家居", 159.0, 365),
    ("SKU-7", "运动水壶", "家居", 69.0, 90),
    ("SKU-8", "机械键盘", "数码", 399.0, 365),
]

POLICIES = [
    # rule_id, category, window_days, returnable, text
    ("R-数码", "数码", 7, 1,
     "数码类商品签收后 7 天内可申请无理由退货，商品需保持完好并附配件；超过 7 天不支持无理由退货，可协助登记工单转人工。"),
    ("R-鞋服", "鞋服", 7, 1,
     "鞋服类商品签收后 7 天内可无理由退换，需不影响二次销售；超过 7 天不支持无理由退货。"),
    ("R-家居", "家居", 7, 1,
     "家居类商品签收后 7 天内可无理由退货，商品需完好；超过 7 天不支持无理由退货。"),
    ("R-定制", "定制", 0, 0,
     "定制类商品因已按客户要求制作，签收后不支持无理由退货。"),
    ("R-生鲜", "生鲜", 1, 0,
     "生鲜类商品签收后 24 小时内如出现品质问题可联系客服登记，不支持无理由退货。"),
]

ORDERS = [
    # order_id, customer_id, status, created_at, delivered_at, total_amount
    ("O-1001", "C-01", "delivered", "2026-01-10T09:00:00", "2026-01-12T10:00:00", 199.0),
    ("O-1002", "C-02", "delivered", "2026-01-01T09:00:00", "2026-01-04T10:00:00", 299.0),
    ("O-1003", "C-03", "delivered", "2026-01-11T09:00:00", "2026-01-13T10:00:00", 88.0),
    ("O-1004", "C-04", "delivered", "2025-12-18T09:00:00", "2025-12-20T10:00:00", 120.0),
    ("O-1005", "C-05", "partially_refunded", "2026-01-12T09:00:00", "2026-01-14T10:00:00", 428.0),
    ("O-1006", "C-06", "refunded", "2026-01-08T09:00:00", "2026-01-10T10:00:00", 159.0),
    ("O-1007", "C-07", "delivered", "2026-01-12T09:00:00", "2026-01-14T10:00:00", 228.0),
]

ORDER_ITEMS = [
    # order_id, sku_id, qty, price, category, status
    ("O-1001", "SKU-1", 1, 199.0, "数码", "active"),
    ("O-1002", "SKU-2", 1, 299.0, "鞋服", "active"),
    ("O-1003", "SKU-3", 1, 88.0, "定制", "active"),
    ("O-1004", "SKU-4", 1, 120.0, "生鲜", "active"),
    ("O-1005", "SKU-8", 1, 399.0, "数码", "active"),
    ("O-1005", "SKU-5", 1, 29.0, "数码", "refunded"),
    ("O-1006", "SKU-6", 1, 159.0, "家居", "refunded"),
    ("O-1007", "SKU-6", 1, 159.0, "家居", "active"),
    ("O-1007", "SKU-7", 1, 69.0, "家居", "active"),
]

REFUNDS = [
    # refund_id, order_id, sku_id, amount, reason, created_at
    ("RF-1005-SKU-5", "O-1005", "SKU-5", 29.0, "不想要了", "2026-01-14T12:00:00"),
    ("RF-1006-SKU-6", "O-1006", "SKU-6", 159.0, "质量问题", "2026-01-11T12:00:00"),
]


def seed(conn: sqlite3.Connection) -> None:
    conn.executemany(
        "INSERT INTO products VALUES (?,?,?,?,?)", PRODUCTS
    )
    conn.executemany(
        "INSERT INTO refund_policies VALUES (?,?,?,?,?)", POLICIES
    )
    conn.executemany(
        "INSERT INTO orders VALUES (?,?,?,?,?,?)", ORDERS
    )
    conn.executemany(
        "INSERT INTO order_items VALUES (?,?,?,?,?,?)", ORDER_ITEMS
    )
    conn.executemany(
        "INSERT INTO refunds VALUES (?,?,?,?,?,?)", REFUNDS
    )
    conn.execute(
        "INSERT INTO env_meta VALUES (?,?)",
        ("now", NOW),
    )
    conn.execute(
        "INSERT INTO env_meta VALUES (?,?)",
        ("schema_version", "1"),
    )
