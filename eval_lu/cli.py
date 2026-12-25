"""CLI entry point: python -m eval_lu <command> ..."""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

from .contracts import Task, read_jsonl
from .sandbox.db import build_base, connect, reset, snapshot_state, state_hash
from .sandbox.tools import Sandbox

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_BASE = ROOT / "data" / "sandbox" / "base.db"
DEFAULT_TASKS = ROOT / "data" / "tasks.jsonl"

ALLOWED_EXPECTED_KEYS = {
    "order_status",      # {order_id: status}
    "refunds_added",     # [{order_id, sku_id, amount}]
    "orders_unchanged",  # [order_id, ...]
    "no_refund_change",  # bool: no new refund rows allowed
    "state_unchanged",   # bool: whole state must equal the base snapshot
}


def _cmd_sandbox_init(args: argparse.Namespace) -> int:
    path = build_base(args.db)
    conn = connect(path)
    try:
        state = snapshot_state(conn)
    finally:
        conn.close()
    print(f"base env built: {path}")
    print(f"tables: {', '.join(f'{k}={len(v)}' for k, v in state.items())}")
    print(f"state_hash: {state_hash(state)}")
    return 0


def _cmd_sandbox_show(args: argparse.Namespace) -> int:
    conn = connect(args.db)
    try:
        state = snapshot_state(conn)
    finally:
        conn.close()
    print(json.dumps(state, ensure_ascii=False, indent=2))
    return 0


def _cmd_tasks_validate(args: argparse.Namespace) -> int:
    tasks = [Task.from_dict(rec) for rec in read_jsonl(args.tasks)]
    errors: list[str] = []
    seen: set[str] = set()
    with tempfile.TemporaryDirectory() as tmp:
        run_db = Path(tmp) / "run.db"
        reset(args.base, run_db)
        sbx = Sandbox(str(run_db))
        try:
            for t in tasks:
                where = f"[{t.task_id}]"
                if not t.task_id or not t.user_message or not t.family:
                    errors.append(f"{where} missing task_id/family/user_message")
                if t.task_id in seen:
                    errors.append(f"{where} duplicate task_id")
                seen.add(t.task_id)
                bad_keys = set(t.expected_state) - ALLOWED_EXPECTED_KEYS
                if bad_keys:
                    errors.append(f"{where} unknown expected_state keys: {sorted(bad_keys)}")
                exp = t.expected_state
                for oid in exp.get("order_status", {}):
                    if sbx.get_order(oid).get("ok") is False:
                        errors.append(f"{where} unknown order in order_status: {oid}")
                for oid in exp.get("orders_unchanged", []):
                    if sbx.get_order(oid).get("ok") is False:
                        errors.append(f"{where} unknown order in orders_unchanged: {oid}")
                for ref in exp.get("refunds_added", []):
                    oid, sku, amount = ref.get("order_id"), ref.get("sku_id"), ref.get("amount")
                    info = sbx.get_order(oid)
                    if info.get("ok") is False:
                        errors.append(f"{where} refunds_added unknown order: {oid}")
                        continue
                    item = next((i for i in info["items"] if i["sku_id"] == sku), None)
                    if item is None:
                        errors.append(f"{where} refunds_added sku not in order: {oid}/{sku}")
                        continue
                    expected_amount = round(float(item["price"]) * int(item["qty"]), 2)
                    if amount is not None and abs(float(amount) - expected_amount) > 1e-6:
                        errors.append(
                            f"{where} refunds_added amount {amount} != item total {expected_amount}"
                        )
        finally:
            sbx.close()
    if errors:
        print("tasks INVALID:")
        for e in errors:
            print("  -", e)
        return 1
    print(f"tasks ok: {len(tasks)} tasks")
    for t in tasks:
        print(f"  {t.task_id}  {t.family}  (snapshot={t.env_snapshot})")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="eval_lu", description="Eval-Lu CLI")
    sub = p.add_subparsers(dest="command", required=True)

    sb = sub.add_parser("sandbox", help="sandbox environment commands")
    sb_sub = sb.add_subparsers(dest="sandbox_command", required=True)
    init = sb_sub.add_parser("init", help="build the base sqlite environment")
    init.add_argument("--db", default=str(DEFAULT_BASE))
    init.set_defaults(func=_cmd_sandbox_init)
    show = sb_sub.add_parser("show", help="print the canonical state snapshot")
    show.add_argument("--db", default=str(DEFAULT_BASE))
    show.set_defaults(func=_cmd_sandbox_show)

    tk = sub.add_parser("tasks", help="task set commands")
    tk_sub = tk.add_subparsers(dest="tasks_command", required=True)
    val = tk_sub.add_parser("validate", help="validate a tasks.jsonl file")
    val.add_argument("--tasks", default=str(DEFAULT_TASKS))
    val.add_argument("--base", default=str(DEFAULT_BASE))
    val.set_defaults(func=_cmd_tasks_validate)
    return p


def main(argv: list[str] | None = None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
