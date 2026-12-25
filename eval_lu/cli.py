"""CLI entry point: python -m eval_lu <command> ..."""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path
from typing import Any

from .calibrate import judge_human_report
from .contracts import Evidence, Label, Task, Verdict, read_jsonl, write_jsonl
from .engine import evaluate_task, load_base_state
from .judge import load_rubric, run_judge_for_evidence
from .report import build_report, evaluate_gate, load_gate, load_verdicts, write_report
from .sandbox.db import build_base, connect, reset, snapshot_state, state_hash
from .sandbox.tools import Sandbox
from .subjects import CONFIGS, MUTANTS, run_agent, run_mutant, run_rules
from .subjects.llm import LLMClient

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_BASE = ROOT / "data" / "sandbox" / "base.db"
DEFAULT_TASKS = ROOT / "data" / "tasks.jsonl"
DEFAULT_RUBRIC = ROOT / "data" / "rubric.json"
DEFAULT_LABELS = ROOT / "data" / "labels.jsonl"
DEFAULT_GATE = ROOT / "config" / "gate.toml"
DEFAULT_RUNS = ROOT / "runs" / "default"
DEFAULT_REPORT = ROOT / "reports" / "latest"

ALLOWED_EXPECTED_KEYS = {
    "order_status",
    "refunds_added",
    "item_status",
    "orders_unchanged",
    "no_refund_change",
    "state_unchanged",
}


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------
def _load_tasks(path: str | Path | None) -> list[Task]:
    return [Task.from_dict(r) for r in read_jsonl(str(path or DEFAULT_TASKS))]


def _ensure_base(path: str | Path) -> Path:
    p = Path(path)
    if not p.exists():
        build_base(p)
    return p


def _load_evidence(runs_dir: Path) -> list[Evidence]:
    p = runs_dir / "evidence.jsonl"
    if not p.exists():
        return []
    return [Evidence.from_dict(r) for r in read_jsonl(str(p))]


def _judge_verdicts(runs_dir: Path) -> tuple[dict[str, list[Verdict]], dict[str, dict[str, list[str]]]]:
    by_run: dict[str, list[Verdict]] = {}
    repeats: dict[str, dict[str, list[str]]] = {}
    p = runs_dir / "judge.jsonl"
    if not p.exists():
        return by_run, repeats
    for rec in read_jsonl(str(p)):
        v = Verdict.from_dict(rec)
        by_run.setdefault(v.run_id, []).append(v)
        repeats.setdefault(v.run_id, {})[v.assertion_id.removeprefix("J:")] = rec.get("repeats", [])
    return by_run, repeats


# --------------------------------------------------------------------------
# sandbox / tasks
# --------------------------------------------------------------------------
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
    tasks = _load_tasks(args.tasks)
    errors: list[str] = []
    seen: set[str] = set()
    _ensure_base(args.base)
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
                for ref in exp.get("item_status", []):
                    oid, sku = ref.get("order_id"), ref.get("sku_id")
                    info = sbx.get_order(oid)
                    if info.get("ok") is False:
                        errors.append(f"{where} item_status unknown order: {oid}")
                        continue
                    if not any(i["sku_id"] == sku for i in info["items"]):
                        errors.append(f"{where} item_status sku not in order: {oid}/{sku}")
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


# --------------------------------------------------------------------------
# run / assert / judge / calibrate / report
# --------------------------------------------------------------------------
def _cmd_run(args: argparse.Namespace) -> int:
    tasks = _load_tasks(args.tasks)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    configs = [c.strip() for c in args.configs.split(",") if c.strip()]
    _ensure_base(args.base)
    base_state = load_base_state(args.base)
    base_refund_ids = [r.get("refund_id") for r in base_state.get("refunds", [])]
    llm = LLMClient() if any(c in CONFIGS for c in configs) else None

    records: list[Evidence] = []
    for task in tasks:
        for cfg in configs:
            for k in range(args.k):
                with tempfile.TemporaryDirectory() as tmp:
                    run_db = reset(args.base, Path(tmp) / "run.db")
                    sbx = Sandbox(str(run_db))
                    try:
                        if cfg == "rules":
                            ev = run_rules(task, sbx, config="rules", run_index=k)
                        elif cfg.startswith("mutant-"):
                            ev = run_mutant(task, sbx, cfg.removeprefix("mutant-"), run_index=k)
                        elif cfg in CONFIGS:
                            assert llm is not None
                            ev = run_agent(task, sbx, config=cfg, run_index=k, llm=llm)
                        else:
                            raise SystemExit(f"unknown config: {cfg} (valid: rules, mutant-*, {', '.join(CONFIGS)})")
                    finally:
                        sbx.close()
                ev.meta["base_refund_ids"] = base_refund_ids
                records.append(ev)
                print(f"run {ev.run_id}: reply={ev.final_reply[:60]!r}")
    write_jsonl(str(out / "evidence.jsonl"), [e.to_dict() for e in records])
    print(f"wrote {len(records)} evidence records -> {out / 'evidence.jsonl'}")
    return 0


def _cmd_assert(args: argparse.Namespace) -> int:
    runs = Path(args.runs)
    tasks = _load_tasks(args.tasks)
    tmap = {t.task_id: t for t in tasks}
    _ensure_base(args.base)
    evs = _load_evidence(runs)
    base_state = load_base_state(args.base)
    verdicts: list[Verdict] = []
    for ev in evs:
        task = tmap.get(ev.task_id)
        if task is None:
            print(f"skip {ev.run_id}: task {ev.task_id} not found")
            continue
        vs = evaluate_task(ev, task, base_state)
        verdicts.extend(vs)
        fails = [v for v in vs if v.result == "FAIL"]
        print(f"{ev.run_id}: {len(vs)} assertions, {len(fails)} FAIL")
        for v in fails:
            print(f"   FAIL {v.assertion_id}: {v.detail}")
    write_jsonl(str(runs / "verdicts.jsonl"), [v.to_dict() for v in verdicts])
    print(f"wrote {len(verdicts)} verdicts -> {runs / 'verdicts.jsonl'}")
    return 0


def _cmd_judge(args: argparse.Namespace) -> int:
    runs = Path(args.runs)
    tasks = {t.task_id: t for t in _load_tasks(args.tasks)}
    rubric = load_rubric(args.rubric)
    if args.items:
        wanted = {i.strip() for i in args.items.split(",") if i.strip()}
        items = [i for i in rubric["items"] if i["id"] in wanted]
    else:
        items = rubric["items"]
    evs = _load_evidence(runs)
    llm = LLMClient()
    records: list[dict[str, Any]] = []
    all_repeats: dict[str, dict[str, list[str]]] = {}
    for ev in evs:
        task = tasks.get(ev.task_id)
        user_message = task.user_message if task else ""
        verdicts, votes = run_judge_for_evidence(
            ev, rubric, llm, items=items, repeats=args.repeats, user_message=user_message
        )
        all_repeats[ev.run_id] = votes
        for v in verdicts:
            rec = v.to_dict()
            rec["repeats"] = votes.get(v.assertion_id.removeprefix("J:"), [])
            records.append(rec)
        print(f"judged {ev.run_id}: " + ", ".join(f"{v.assertion_id}={v.result}" for v in verdicts))
    write_jsonl(str(runs / "judge.jsonl"), records)
    (runs / "judge_repeats.json").write_text(
        json.dumps(all_repeats, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"wrote {len(records)} judge verdicts -> {runs / 'judge.jsonl'}")
    return 0


def _cmd_calibrate(args: argparse.Namespace) -> int:
    runs = Path(args.runs)
    labels_path = Path(args.labels)
    if not labels_path.exists():
        print(f"labels file not found: {labels_path}")
        return 1
    labels = [Label.from_dict(r) for r in read_jsonl(str(labels_path))]
    human_by_run = {l.run_id: l.item_results for l in labels}
    judge_by_run, _ = _judge_verdicts(runs)
    judge_map = {
        run_id: {v.assertion_id.removeprefix("J:"): v.result for v in vs}
        for run_id, vs in judge_by_run.items()
    }
    report = judge_human_report(judge_map, human_by_run)
    (runs / "calibration.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


def _cmd_report(args: argparse.Namespace) -> int:
    runs = Path(args.runs)
    evs = _load_evidence(runs)
    if not evs:
        print(f"no evidence in {runs}")
        return 1
    tasks = _load_tasks(args.tasks)
    family_of = {t.task_id: t.family for t in tasks}
    verdicts_by_run = load_verdicts(runs / "verdicts.jsonl")
    judge_by_run, judge_repeats = _judge_verdicts(runs)
    report = build_report(evs, verdicts_by_run, judge_by_run, judge_repeats, family_of)
    exit_code = 0
    if args.gate:
        gate_cfg = load_gate(args.gate)
        report["gate"] = evaluate_gate(report, gate_cfg)
        exit_code = 0 if report["gate"]["passed"] else 1
    md = write_report(report, args.out)
    print(f"report written: {md}")
    if report.get("gate"):
        g = report["gate"]
        print(f"gate passed: {g['passed']}")
        for r in g["reasons"]:
            print("  -", r)
    return exit_code


def _cmd_e2(args: argparse.Namespace) -> int:
    from experiments.run_e2 import run_e2

    return run_e2(out_path=args.out)


def _cmd_e3(args: argparse.Namespace) -> int:
    from experiments.run_e3_adversarial import main as e3main

    argv: list[str] = ["--repeats", str(args.repeats), "--out", args.out]
    if args.judge:
        argv.append("--judge")
    return int(e3main(argv))


def _cmd_ui(args: argparse.Namespace) -> int:
    from .ui.app import create_app

    app = create_app(
        runs_dir=Path(args.runs),
        labels_path=Path(args.labels),
        rubric_path=Path(args.rubric),
        report_dir=Path(args.report),
    )
    print(f"Eval-Lu UI: http://{args.host}:{args.port}/  (runs={args.runs})")
    app.run(host=args.host, port=args.port, debug=False)
    return 0


# --------------------------------------------------------------------------
# parser
# --------------------------------------------------------------------------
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

    run = sub.add_parser("run", help="run tasks x configs x k, write evidence.jsonl")
    run.add_argument("--tasks", default=str(DEFAULT_TASKS))
    run.add_argument("--configs", default="rules", help="comma list: rules, mutant-<name>, strong, weak, degraded")
    run.add_argument("--k", type=int, default=1)
    run.add_argument("--out", default=str(DEFAULT_RUNS))
    run.add_argument("--base", default=str(DEFAULT_BASE))
    run.set_defaults(func=_cmd_run)

    asrt = sub.add_parser("assert", help="evaluate code assertions on evidence.jsonl")
    asrt.add_argument("--runs", default=str(DEFAULT_RUNS))
    asrt.add_argument("--tasks", default=str(DEFAULT_TASKS))
    asrt.add_argument("--base", default=str(DEFAULT_BASE))
    asrt.set_defaults(func=_cmd_assert)

    jdg = sub.add_parser("judge", help="run the binary judge on evidence.jsonl")
    jdg.add_argument("--runs", default=str(DEFAULT_RUNS))
    jdg.add_argument("--tasks", default=str(DEFAULT_TASKS))
    jdg.add_argument("--rubric", default=str(DEFAULT_RUBRIC))
    jdg.add_argument("--items", default="", help="comma list of rubric item ids (default: all)")
    jdg.add_argument("--repeats", type=int, default=3)
    jdg.set_defaults(func=_cmd_judge)

    cal = sub.add_parser("calibrate", help="judge vs human labels: TPR/TNR, kappa")
    cal.add_argument("--runs", default=str(DEFAULT_RUNS))
    cal.add_argument("--labels", default=str(DEFAULT_LABELS))
    cal.set_defaults(func=_cmd_calibrate)

    rep = sub.add_parser("report", help="aggregate report + gate")
    rep.add_argument("--runs", default=str(DEFAULT_RUNS))
    rep.add_argument("--tasks", default=str(DEFAULT_TASKS))
    rep.add_argument("--out", default=str(DEFAULT_REPORT))
    rep.add_argument("--gate", default=str(DEFAULT_GATE))
    rep.set_defaults(func=_cmd_report)

    e2 = sub.add_parser("e2", help="run the mutant detection (E2) experiment")
    e2.add_argument("--out", default=str(ROOT / "reports" / "e2_report.md"))
    e2.set_defaults(func=_cmd_e2)

    e3 = sub.add_parser("e3", help="run the adversarial evidence (E3) experiment")
    e3.add_argument("--judge", action="store_true", help="also run the binary judge (uses API)")
    e3.add_argument("--repeats", type=int, default=1)
    e3.add_argument("--out", default=str(ROOT / "reports" / "e3_adversarial.md"))
    e3.set_defaults(func=_cmd_e3)

    ui = sub.add_parser("ui", help="start the local Flask UI (label + report pages)")
    ui.add_argument("--runs", default=str(DEFAULT_RUNS))
    ui.add_argument("--labels", default=str(DEFAULT_LABELS))
    ui.add_argument("--rubric", default=str(DEFAULT_RUBRIC))
    ui.add_argument("--report", default=str(DEFAULT_REPORT))
    ui.add_argument("--host", default="127.0.0.1")
    ui.add_argument("--port", type=int, default=8000)
    ui.set_defaults(func=_cmd_ui)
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
