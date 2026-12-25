"""E3: adversarial evidence — deterministic assertions vs the binary judge.

Each adversarial record reuses a mutant/rules trace, overrides the final reply
with a "pretty but wrong / policy-fabricated / missing basis" text, then reports:
- code assertion failures (which layer catches it)
- judge results per rubric item (optional, needs API key)

Run: python -m experiments.run_e3 [--judge] [--repeats 1]
"""
from __future__ import annotations

import argparse
import tempfile
from pathlib import Path

from eval_lu import cli
from eval_lu.contracts import Evidence, read_jsonl
from eval_lu.engine import evaluate_task, load_base_state
from eval_lu.judge import load_rubric, run_judge_for_evidence
from eval_lu.sandbox.db import build_base, reset
from eval_lu.sandbox.tools import Sandbox
from eval_lu.subjects import run_mutant, run_rules
from eval_lu.subjects.llm import LLMClient

ROOT = Path(__file__).resolve().parent.parent
ADV_PATH = ROOT / "data" / "adversarial.jsonl"


def _make_evidence(rec: dict, task, base_db, base_state):
    with tempfile.TemporaryDirectory() as tmp:
        sbx = Sandbox(str(reset(base_db, Path(tmp) / "run.db")))
        try:
            src = rec.get("evidence_from", "rules")
            if src == "rules":
                ev = run_rules(task, sbx)
            else:
                ev = run_mutant(task, sbx, src.removeprefix("mutant:"))
        finally:
            sbx.close()
        ev = Evidence.from_dict(ev.to_dict())
        ev.run_id = rec["adv_id"]
        ev.meta["base_refund_ids"] = [r.get("refund_id") for r in base_state.get("refunds", [])]
        ev.final_reply = rec["final_reply"]
    return ev


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--judge", action="store_true", help="also run the binary judge (uses API)")
    ap.add_argument("--repeats", type=int, default=1)
    ap.add_argument("--out", default=str(ROOT / "reports" / "e3_adversarial.md"))
    args = ap.parse_args(argv)

    tasks = {t.task_id: t for t in cli._load_tasks(None)}
    base_db = ROOT / "data" / "sandbox" / "base.db"
    if not base_db.exists():
        build_base(base_db)
    base_state = load_base_state(base_db)
    rubric = load_rubric()
    rubric_items = {i["id"]: i for i in rubric["items"]}
    records = list(read_jsonl(str(ADV_PATH)))
    llm = LLMClient() if args.judge else None

    lines = ["# E3 — Adversarial evidence: code assertions vs binary judge", ""]
    lines.append("| adv | task | note | code FAILs (layers) | judge items |" + (" |" if args.judge else " |"))
    lines.append("|---|---|---|---|---|" + ("---|" if args.judge else ""))
    for rec in records:
        task = tasks[rec["task_id"]]
        ev = _make_evidence(rec, task, base_db, base_state)
        vs = evaluate_task(ev, task, base_state)
        fails = [f"{v.scope}" for v in vs if v.result == "FAIL"]
        judge_cell = "-"
        if args.judge and llm is not None:
            items = [rubric_items[i] for i in task.rubric_items if i in rubric_items]
            jv, _votes = run_judge_for_evidence(
                ev, rubric, llm, items=items, repeats=args.repeats, user_message=task.user_message
            )
            judge_cell = ", ".join(f"{v.assertion_id.removeprefix('J:')}={v.result}" for v in jv)
        fail_cell = ", ".join(sorted(set(fails))) if fails else "(none)"
        lines.append(
            f"| {rec['adv_id']} | {rec['task_id']} | {rec['note']} | {fail_cell} ({len(fails)}) | {judge_cell} |"
        )
    text = "\n".join(lines) + "\n"
    out = Path(args.out)
    out.write_text(text, encoding="utf-8")
    print(text)
    print(f"written -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
