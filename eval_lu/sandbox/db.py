"""SQLite helpers for the sandbox domain: build, reset, snapshot."""
from __future__ import annotations

import hashlib
import json
import shutil
import sqlite3
from pathlib import Path

from .seed import NOW, seed

SCHEMA_PATH = Path(__file__).with_name("schema.sql")

# Fixed order and primary-key order so snapshots are canonical.
TABLES = [
    ("products", ["sku_id"]),
    ("refund_policies", ["rule_id"]),
    ("orders", ["order_id"]),
    ("order_items", ["order_id", "sku_id"]),
    ("refunds", ["refund_id"]),
    ("tickets", ["ticket_id"]),
    ("env_meta", ["key"]),
]


def connect(path: str | Path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def now(conn: sqlite3.Connection) -> str:
    row = conn.execute("SELECT value FROM env_meta WHERE key='now'").fetchone()
    if row is None:
        raise RuntimeError("env_meta.now missing")
    return row["value"]


def snapshot_state(conn: sqlite3.Connection) -> dict[str, list[dict]]:
    """Canonical terminal-state snapshot: fixed table order, sorted rows."""
    state: dict[str, list[dict]] = {}
    for table, keys in TABLES:
        order_by = ", ".join(keys)
        rows = conn.execute(f"SELECT * FROM {table} ORDER BY {order_by}").fetchall()
        state[table] = [dict(r) for r in rows]
    return state


def state_hash(state: dict[str, list[dict]]) -> str:
    payload = json.dumps(state, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def build_base(db_path: str | Path) -> Path:
    """Create a fresh base environment from schema + deterministic seed."""
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path.exists():
        db_path.unlink()
    conn = connect(db_path)
    try:
        conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
        seed(conn)
        conn.commit()
    finally:
        conn.close()
    return db_path


def reset(base_db: str | Path, run_db: str | Path) -> Path:
    """Reset = copy the base sqlite file. Cheap and fully deterministic."""
    run_db = Path(run_db)
    run_db.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(base_db, run_db)
    return run_db
