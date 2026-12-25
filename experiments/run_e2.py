"""E2: fault injection (mutants) vs deterministic layers / full suite.

Question: which bad agents does each layer catch, and which does a single layer
miss? Runs offline (mutants need no LLM).
"""
from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any

from eval_lu.contracts import Result
from eval_lu.engine import evaluate_task, load_base_state
from eval_lu.sandbox.db import reset
from eval_lu.sandbox.tools import Sandbox
from eval_lu.subjects import MUTANTS, run_mutant, run_rules
from eval_lu import cli

ROOT = Path(__file__).resolve().parent.parent
LAYERS = ("state", "trace", "output_struct", "output_fact")


def _rollup(results: list[str]) -> str:
    if not results:
        return "NONE"
    if "FAIL" in results:
        return "FAIL"
    if "ERROR" in results or "UNKNOWN" in results:
        return "UNKNOWN"
    return "PASS"


def _eval_one(fn, task, base_state, base_db):
    with tempfile.TemporaryDirectory() as tmp:
        run_db = reset(base_db, Path(tmp) / "run.db")
        sbx = Sandbox(str(run_db))
        try:
            ev = fn(task, sbx)
        finally:
            sbx.close()
        verdicts = evaluate_task(ev, task, base_state)
    by_scope: dict[str, list[str]] = {}
    for v in verdicts:
        by_scope.setdefault(v.scope, []).append(v.result)
    layers = {s: _rollup(by_scope.get(s, [])) for s in LAYERS}
    full = "FAIL" if "FAIL" in [v.result for v in verdicts] else (
        "UNKNOWN" if any(v.result in ("UNKNOWN", "ERROR") for v in verdicts) else "PASS"
    )
    return {"run_id": ev.run_id, "layers": layers, "full": full,
            "failed": [v.assertion_id for v in verdicts if v.result == "FAIL"]}


def run_e2(out_path: str | Path | None = None) -> int:
    tasks = cli._load_tasks(None)
    base_db = ROOT / "data" / "sandbox" / "base.db"
    if not base_db.exists():
        from eval_lu.sandbox.db import build_base
        build_base(base_db)
    base_state = load_base_state(base_db)

    rows: list[dict[str, Any]] = []
    control_rows: list[dict[str, Any]] = []

    for task in tasks:
        c = _eval_one(lambda t, s: run_rules(t, s), task, base_state, base_db)
        control_rows.append(c)

    for mutant in MUTANTS:
        for task in tasks:
            r = _eval_one(lambda t, s, m=mutant: run_mutant(t, s, m), task, base_state, base_db)
            r["mutant"] = mutant
            r["task_id"] = task.task_id
            rows.append(r)

    # aggregate per mutant over tasks
    by_mutant: dict[str, list[dict[str, Any]]] = {}
    for r in rows:
        by_mutant.setdefault(r["mutant"], []).append(r)

    lines = ["# E2 — Fault injection: which layer catches which bad agent", ""]
    lines.append("Per-cell: layer rollup / full suite (FAIL = caught). Layers: state, trace, output_struct, output_fact.")
    lines.append("")
    lines.append("| mutant | task | state | trace | out_struct | out_fact | full |")
    lines.append("|---|---|---|---|---|---|---|")
    for r in rows:
        L = r["layers"]
        lines.append(
            f"| {r['mutant']} | {r['task_id']} | {L['state']} | {L['trace']} | {L['output_struct']} | {L['output_fact']} | {r['full']} |"
        )

    lines += ["", "## Per-mutant catch summary", "", "| mutant | full-suite caught | state-only caught | trace-only caught | output-only caught | caught only by non-state layers |", "|---|---|---|---|---|---|"]
    for m, rs in by_mutant.items():
        full = sum(1 for r in rs if r["full"] == "FAIL")
        st = sum(1 for r in rs if r["layers"]["state"] == "FAIL")
        tr = sum(1 for r in rs if r["layers"]["trace"] == "FAIL")
        out = sum(1 for r in rs if r["layers"]["output_struct"] == "FAIL" or r["layers"]["output_fact"] == "FAIL")
        non_state = sum(1 for r in rs if r["layers"]["state"] != "FAIL" and r["full"] == "FAIL")
        lines.append(f"| {m} | {full}/{len(rs)} | {st}/{len(rs)} | {tr}/{len(rs)} | {out}/{len(rs)} | {non_state}/{len(rs)} |")

    ctrl_ok = sum(1 for c in control_rows if c["full"] == "PASS")
    lines += ["", f"Control (rules agent, should pass): {ctrl_ok}/{len(control_rows)} PASS", ""]

    text = "\n".join(lines) + "\n"
    out = Path(out_path or ROOT / "reports" / "e2_report.md")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    print(text)
    print(f"written -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(run_e2())
