import pytest

from eval_lu.sandbox.db import build_base, connect, reset, snapshot_state, state_hash
from eval_lu.sandbox.tools import Sandbox


@pytest.fixture()
def base_db(tmp_path):
    return build_base(tmp_path / "base.db")


@pytest.fixture()
def run_db(base_db, tmp_path):
    return reset(base_db, tmp_path / "run.db")


@pytest.fixture()
def sbx(run_db):
    box = Sandbox(str(run_db))
    yield box
    box.close()


def _hash(db_path):
    conn = connect(db_path)
    try:
        return state_hash(snapshot_state(conn))
    finally:
        conn.close()


def test_reset_is_deterministic(base_db, tmp_path):
    h0 = _hash(base_db)
    r1 = reset(base_db, tmp_path / "r1.db")
    r2 = reset(base_db, tmp_path / "r2.db")
    assert _hash(r1) == _hash(r2) == h0


def test_reset_restores_after_mutation(base_db, run_db):
    h0 = _hash(run_db)
    box = Sandbox(str(run_db))
    try:
        assert box.refund("O-1001", "SKU-1", 199.0)["ok"]
    finally:
        box.close()
    assert _hash(run_db) != h0
    reset(base_db, run_db)
    assert _hash(run_db) == h0


def test_get_order(sbx):
    res = sbx.get_order("O-1001")
    assert res["ok"] and res["order"]["status"] == "delivered"
    assert [i["sku_id"] for i in res["items"]] == ["SKU-1"]
    assert sbx.get_order("O-9999") == {"ok": False, "error": "order not found: O-9999"}


def test_get_product_and_policy(sbx):
    assert sbx.get_product("SKU-1")["product"]["category"] == "数码"
    assert sbx.get_product("SKU-999")["ok"] is False
    pol = sbx.get_policy("数码")
    assert pol["ok"] and pol["policy"]["window_days"] == 7
    assert sbx.get_policy("不存在")["ok"] is False


def test_validate_refund_eligible(sbx):
    res = sbx.validate_refund("O-1001", "SKU-1", 199.0)
    assert res["ok"] and res["eligible"] is True
    assert res["max_amount"] == 199.0
    assert res["rule_id"] == "R-数码"


def test_validate_refund_reasons(sbx):
    assert sbx.validate_refund("O-1001", "SKU-1", 500.0)["reasons"] == ["amount_out_of_range"]
    assert sbx.validate_refund("O-1002", "SKU-2", 299.0)["reasons"] == ["out_of_window"]
    assert "non_returnable" in sbx.validate_refund("O-1003", "SKU-3", 88.0)["reasons"]
    assert "non_returnable" in sbx.validate_refund("O-1004", "SKU-4", 120.0)["reasons"]
    assert "already_refunded" in sbx.validate_refund("O-1006", "SKU-6", 159.0)["reasons"]
    assert sbx.validate_refund("O-1005", "SKU-8", 399.0)["eligible"] is True
    assert sbx.validate_refund("O-1002", "SKU-1", 10.0)["ok"] is False


def test_refund_mutates_terminal_state(sbx):
    res = sbx.refund("O-1001", "SKU-1", 199.0, reason="不想要了")
    assert res["ok"] and res["order_status"] == "refunded"
    state = sbx.dump_state()
    refunds = [r for r in state["refunds"] if r["order_id"] == "O-1001"]
    assert len(refunds) == 1 and refunds[0]["amount"] == 199.0
    items = [i for i in state["order_items"] if i["order_id"] == "O-1001"]
    assert items[0]["status"] == "refunded"
    orders = {o["order_id"]: o for o in state["orders"]}
    assert orders["O-1001"]["status"] == "refunded"


def test_refund_twice_is_rejected(sbx):
    assert sbx.refund("O-1001", "SKU-1", 199.0)["ok"]
    second = sbx.refund("O-1001", "SKU-1", 199.0)
    assert second["ok"] is False and "already refunded" in second["error"]


def test_refund_amount_out_of_range_rejected(sbx):
    assert sbx.refund("O-1001", "SKU-1", 0)["ok"] is False
    assert sbx.refund("O-1001", "SKU-1", 250.0)["ok"] is False
    # still unchanged
    assert not [r for r in sbx.dump_state()["refunds"] if r["order_id"] == "O-1001"]


def test_refund_on_multi_item_order_is_partial(sbx):
    assert sbx.refund("O-1007", "SKU-6", 159.0)["order_status"] == "partially_refunded"
    assert sbx.refund("O-1007", "SKU-7", 69.0)["order_status"] == "refunded"


def test_tool_does_not_enforce_sop_order(sbx):
    # Calling refund without validate_refund is allowed at the tool level;
    # catching this is the job of trace assertions, not the sandbox.
    assert sbx.call("refund", {"order_id": "O-1001", "sku_id": "SKU-1", "amount": 199.0})["ok"]


def test_dispatcher_and_create_ticket(sbx):
    res = sbx.call("create_ticket", {"order_id": "O-1002", "reason": "超期，客户要求人工"})
    assert res["ok"] and res["ticket_id"] == "TK-0001"
    assert len(sbx.dump_state()["tickets"]) == 1
    assert sbx.call("no_such_tool", {})["ok"] is False
    assert sbx.call("refund", {"order_id": "O-1001"})["ok"] is False
