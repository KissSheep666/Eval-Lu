"""Aggregate evidence + verdicts into a layered report (no weighted composite)."""
from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from ..contracts import Evidence, Result, Verdict, read_jsonl


def load_verdicts(path: str | Path) -> dict[str, list[Verdict]]:
    by_run: dict[str, list[Verdict]] = defaultdict(list)
    p = Path(path)
    if not p.exists():
        return {}
    for rec in read_jsonl(str(p)):
        v = Verdict.from_dict(rec)
        by_run[v.run_id].append(v)
    return dict(by_run)


def _merge_results(results: list[str]) -> str:
    if Result.FAIL.value in results:
        return "FAIL"
    if Result.ERROR.value in results or Result.UNKNOWN.value in results:
        return "INCONCLUSIVE"
    return "PASS"


def _stability(groups: dict[tuple[str, str], list[tuple[int, str]]]) -> dict[str, Any]:
    rows = []
    for (task_id, config), items in sorted(groups.items()):
        items = sorted(items)
        results = [r for _, r in items]
        pass_all = all(r == "PASS" for r in results)
        pass_any = any(r == "PASS" for r in results)
        flake = len({"PASS", "FAIL"} & set(results)) == 2
        rows.append(
            {
                "task_id": task_id,
                "config": config,
                "k": len(results),
                "results": results,
                "pass_all": pass_all,
                "pass_any": pass_any,
                "flake": flake,
            }
        )
    n = len(rows)
    if n == 0:
        return {"k": 0, "groups": 0, "pass_all_rate": None, "pass_any_rate": None, "flake_rate": None, "rows": []}
    return {
        "k": max(r["k"] for r in rows),
        "groups": n,
        "pass_all_rate": sum(r["pass_all"] for r in rows) / n,
        "pass_any_rate": sum(r["pass_any"] for r in rows) / n,
        "flake_rate": sum(r["flake"] for r in rows) / n,
        "rows": rows,
    }


def build_report(
    evidence: list[Evidence],
    verdicts_by_run: dict[str, list[Verdict]],
    judge_by_run: dict[str, list[Verdict]] | None = None,
    judge_repeats: dict[str, dict[str, list[str]]] | None = None,
    family_of: dict[str, str] | None = None,
) -> dict[str, Any]:
    judge_by_run = judge_by_run or {}
    family_of = family_of or {}
    runs: list[dict[str, Any]] = []

    scope_counts: dict[str, Counter] = defaultdict(Counter)
    config_runs: dict[str, list[str]] = defaultdict(list)
    family_runs: dict[str, list[str]] = defaultdict(list)
    assertion_fail: Counter = Counter()
    judge_item_counter: dict[str, Counter] = defaultdict(Counter)

    for ev in evidence:
        code_v = verdicts_by_run.get(ev.run_id, [])
        judge_v = judge_by_run.get(ev.run_id, [])
        code_results = [v.result for v in code_v]
        all_results = code_results + [v.result for v in judge_v]
        for v in code_v:
            scope_counts[v.scope or "unknown"][v.result] += 1
            if v.result == Result.FAIL.value:
                assertion_fail[v.assertion_id] += 1
        for v in judge_v:
            item = v.assertion_id.removeprefix("J:")
            judge_item_counter[item][v.result] += 1
        code_result = _merge_results(code_results) if code_v else "INCONCLUSIVE"
        overall = _merge_results(all_results) if all_results else "INCONCLUSIVE"
        row = {
            "run_id": ev.run_id,
            "task_id": ev.task_id,
            "family": family_of.get(ev.task_id, ""),
            "config": ev.config,
            "run_index": ev.run_index,
            "code_result": code_result,
            "overall": overall,
            "layers": {v.scope: v.result for v in code_v if v.result == Result.FAIL.value}
            or {},
        }
        runs.append(row)
        config_runs[ev.config].append(code_result)
        family_runs[family_of.get(ev.task_id, "?")].append(code_result)

    def pass_rate(results: list[str]) -> float | None:
        return sum(1 for r in results if r == "PASS") / len(results) if results else None

    layers = {
        scope: {
            "pass": c.get("PASS", 0),
            "fail": c.get("FAIL", 0),
            "unknown": c.get("UNKNOWN", 0),
            "error": c.get("ERROR", 0),
            "total": sum(c.values()),
        }
        for scope, c in sorted(scope_counts.items())
    }
    configs = {
        cfg: {
            "runs": len(rs),
            "pass_rate": pass_rate(rs),
            "results": {k: rs.count(k) for k in ("PASS", "FAIL", "INCONCLUSIVE")},
        }
        for cfg, rs in sorted(config_runs.items())
    }
    families = {fam: {"runs": len(rs), "pass_rate": pass_rate(rs)} for fam, rs in sorted(family_runs.items())}

    groups: dict[tuple[str, str], list[tuple[int, str]]] = defaultdict(list)
    for r in runs:
        groups[(r["task_id"], r["config"])].append((r["run_index"], r["code_result"]))
    stability = _stability(groups)

    code_mandatory_fail = sum(1 for vs in verdicts_by_run.values() for v in vs if v.result == Result.FAIL.value)

    judge_section: dict[str, Any] | None = None
    if judge_by_run:
        items = {}
        for item, c in sorted(judge_item_counter.items()):
            total = sum(c.values())
            items[item] = {
                "total": total,
                "pass_rate": c.get("PASS", 0) / total if total else None,
                "unknown_rate": (c.get("UNKNOWN", 0) + c.get("ERROR", 0)) / total if total else None,
            }
        consistency = None
        if judge_repeats:
            votes = [v for by_item in judge_repeats.values() for v in by_item.values() if v]
            if votes:
                consistency = sum(1 for v in votes if len(set(v)) == 1) / len(votes)
        judge_section = {"items": items, "repeat_consistency": consistency}

    return {
        "runs": runs,
        "configs": configs,
        "families": families,
        "layers": layers,
        "code": {"mandatory_fail": code_mandatory_fail},
        "judge": judge_section,
        "stability": stability,
        "assertion_failures": dict(assertion_fail.most_common()),
    }


def render_markdown(report: dict[str, Any]) -> str:
    lines: list[str] = ["# Eval-Lu Report", ""]
    lines += ["## Configs (deterministic code assertions)", "", "| config | runs | pass rate | PASS | FAIL | INCONCLUSIVE |", "|---|---|---|---|---|---|"]
    for cfg, d in report["configs"].items():
        pr = d["pass_rate"]
        lines.append(
            f"| {cfg} | {d['runs']} | {pr:.2%} | {d['results']['PASS']} | {d['results']['FAIL']} | {d['results']['INCONCLUSIVE']} |"
            if pr is not None
            else f"| {cfg} | {d['runs']} | - | - | - | - |"
        )
    lines += ["", "## Layers (assertion verdict counts)", "", "| scope | pass | fail | unknown | error | total |", "|---|---|---|---|---|---|"]
    for scope, c in report["layers"].items():
        lines.append(f"| {scope} | {c['pass']} | {c['fail']} | {c['unknown']} | {c['error']} | {c['total']} |")
    st = report["stability"]
    lines += ["", "## Stability", ""]
    if st["groups"]:
        lines.append(
            f"- k = {st['k']}, groups = {st['groups']}, pass^k = {st['pass_all_rate']:.2%}, "
            f"pass@k = {st['pass_any_rate']:.2%}, flake rate = {st['flake_rate']:.2%}"
        )
    else:
        lines.append("- no runs")
    js = report.get("judge")
    lines += ["", "## Judge", ""]
    if js:
        lines += ["| item | total | pass rate | unknown rate |", "|---|---|---|---|"]
        for item, d in js["items"].items():
            lines.append(f"| {item} | {d['total']} | {d['pass_rate']:.2%} | {d['unknown_rate']:.2%} |")
        if js.get("repeat_consistency") is not None:
            lines.append(f"\n- repeat consistency (all repeats agree): {js['repeat_consistency']:.2%}")
    else:
        lines.append("- no judge results")
    lines += ["", "## Most frequent failed assertions", ""]
    if report["assertion_failures"]:
        for aid, n in list(report["assertion_failures"].items())[:15]:
            lines.append(f"- {aid}: {n}")
    else:
        lines.append("- none")
    if report.get("gate"):
        g = report["gate"]
        lines += ["", "## Gate", "", f"- passed: **{g['passed']}**"]
        for r in g.get("reasons", []):
            lines.append(f"  - {r}")
    return "\n".join(lines) + "\n"


def write_report(report: dict[str, Any], out_dir: str | Path) -> Path:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    (out / "report.md").write_text(render_markdown(report), encoding="utf-8")
    return out / "report.md"
