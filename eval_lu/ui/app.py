"""Local Flask UI for Eval-Lu.

Information architecture:
- Chat (main): agent conversation with inline tool steps + archived trace +
  human-vs-judge verdict section below the thread.
- Archive: runs table with filters (the old overview).
- Judge rules: rubric items are first-class, editable records.
- Calibration: human labels vs judge verdicts per item (TPR/TNR, kappa).
- Report: aggregated code-assertion report + gate.

Design v2: quiet light-first lab-notebook style — no glass, no gradients, no
shadows; one ink-blue accent; hairline tables; status colors always labelled.
"""
from __future__ import annotations

import html
import json
import re
from pathlib import Path
from typing import Any

from ..calibrate import judge_human_report
from ..contracts import Evidence, Label, Task, Verdict, read_jsonl
from ..engine import derive_assertions
from ..report import load_gate

STATIC_DIR = Path(__file__).resolve().parent / "static"

ICON_CHAT = '<svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M4 5h16v12H9l-5 3z"/></svg>'
ICON_ARCHIVE = '<svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M3 7h18v13H3zM3 3h18v4H3zM9 11h6"/></svg>'
ICON_REPORT = '<svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M4 19V5M4 19h16M8 15v-4M12 15V8M16 15v-6"/></svg>'
ICON_RULES = '<svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M5 4h14v16H5zM8 9h8M8 13h8M8 17h5"/></svg>'
ICON_CALIBRATE = '<svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="3"/><path d="M12 2v2M12 20v2M2 12h2M20 12h2"/></svg>'
ICON_MOON = '<svg class="icon icon-sm icon-moon" viewBox="0 0 24 24" aria-hidden="true"><path d="M20 14.5A8 8 0 019.5 4a8.5 8.5 0 1010.5 10.5z"/></svg>'
ICON_SUN = '<svg class="icon icon-sm icon-sun" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg>'

BASE = """<!doctype html>
<html lang="zh" data-theme="light">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title} · Eval-Lu</title>
<script>
(function(){{try{{var t=localStorage.getItem('eval-lu-theme');if(t)document.documentElement.setAttribute('data-theme',t);}}catch(e){{}}}})();
</script>
<link rel="stylesheet" href="/static/ui.css">
</head>
<body>
<div class="shell {shell_class}">
  <aside class="sidebar">
    <a class="brand" href="/">
      <span class="brand-mark">{px_logo}</span><span class="brand-name">Eval-Lu</span><span class="brand-badge">0.1</span>
    </a>
    <div class="workspace-card">
      <span class="workspace-avatar">{px_shop}</span>
      <div class="workspace-meta"><strong>After-sales domain</strong><span class="mono">base · 6 tools</span></div>
      <svg class="icon chev" viewBox="0 0 24 24" aria-hidden="true"><path d="M8 10l4 4 4-4"/></svg>
    </div>
    <nav class="side-nav">
      <div class="nav-label">Evaluations</div>
      <a class="nav-item {nav_chat}" href="/">{icon_chat}<span>Chat</span><span class="nav-count">{n_runs}</span></a>
      <a class="nav-item {nav_archive}" href="/archive">{icon_archive}<span>Archive</span></a>
      <a class="nav-item {nav_report}" href="/report">{icon_report}<span>Report</span></a>
      <div class="nav-label">Judge</div>
      <a class="nav-item {nav_rules}" href="/judge">{icon_rules}<span>Rules</span><span class="nav-count">{n_rubric}</span></a>
      <a class="nav-item {nav_calibration}" href="/calibration">{icon_calibrate}<span>Calibration</span></a>
    </nav>
    <div class="side-bottom">
      <div class="user-card">
        <span class="avatar avatar-sm avatar-px">{px_avatar}</span>
        <div class="user-meta"><strong>annotator</strong><span>{n_labeled} labeled / {n_runs}</span></div>
        <button class="icon-btn lang-btn" id="langBtn" type="button" aria-label="Switch language">EN</button>
        <button class="icon-btn theme-btn" id="themeBtn" type="button" aria-label="Toggle theme">{icon_moon}{icon_sun}</button>
      </div>
    </div>
  </aside>
  <main class="main">
    <header class="topbar">
      <div class="mobile-brand"><span class="brand-mark">{px_logo}</span><span class="brand-name">Eval-Lu</span></div>
      <div class="page-title"><div class="eyebrow">{eyebrow}</div><h1>{title}</h1><div class="page-meta">{meta}</div></div>
      <div class="topbar-right">{topbar_right}</div>
    </header>
    {content}
  </main>
  {panel}
</div>
<div id="toast" class="toast" role="status" aria-live="polite"></div>
<script src="/static/app.js"></script>
<script src="/static/i18n.js"></script>
</body></html>"""


def _esc(value: Any) -> str:
    return html.escape(str(value), quote=True)


def _md_inline(text: str) -> str:
    s = _esc(text)
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"`(.+?)`", r'<code class="inline">\1</code>', s)
    return s


def _md_to_html(md: str) -> str:
    """Tiny markdown subset renderer for report.md (headings, tables, lists)."""
    out: list[str] = []
    lines = md.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
        if not line.strip():
            i += 1
            continue
        if line.startswith("# "):
            out.append(f"<h2>{_md_inline(line[2:])}</h2>")
            i += 1
            continue
        if line.startswith("## "):
            out.append(f"<h3>{_md_inline(line[3:])}</h3>")
            i += 1
            continue
        if line.startswith("### "):
            out.append(f"<h4>{_md_inline(line[4:])}</h4>")
            i += 1
            continue
        if line.startswith("|") and i + 1 < len(lines) and re.match(r"^\s*\|[\s:|-]+\|\s*$", lines[i + 1]):
            header = [c.strip() for c in line.strip().strip("|").split("|")]
            out.append("<table><thead><tr>" + "".join(f"<th>{_md_inline(c)}</th>" for c in header) + "</tr></thead><tbody>")
            i += 2
            while i < len(lines) and lines[i].startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                out.append("<tr>" + "".join(f"<td>{_md_inline(c)}</td>" for c in cells) + "</tr>")
                i += 1
            out.append("</tbody></table>")
            continue
        if line.startswith("- "):
            out.append("<ul>")
            while i < len(lines) and lines[i].startswith("- "):
                out.append(f"<li>{_md_inline(lines[i][2:])}</li>")
                i += 1
            out.append("</ul>")
            continue
        out.append(f"<p>{_md_inline(line)}</p>")
        i += 1
    return "\n".join(out)


def _chip(result: str | None) -> str:
    if result == "PASS":
        return '<span class="chip pass">PASS</span>'
    if result == "FAIL":
        return '<span class="chip fail">FAIL</span>'
    if result in ("INCONCLUSIVE", "UNKNOWN"):
        return '<span class="chip unknown">INCONCLUSIVE</span>'
    if result == "ERROR":
        return '<span class="chip unknown">ERROR</span>'
    return '<span class="chip">NO VERDICT</span>'


def _judge_chip(result: str | None) -> str:
    if result == "PASS":
        return '<span class="chip pass">PASS</span>'
    if result == "FAIL":
        return '<span class="chip fail">FAIL</span>'
    if result == "UNKNOWN":
        return '<span class="chip unknown">UNKNOWN</span>'
    return '<span class="chip">—</span>'


def _kpi(label: str, value: str, cls: str = "") -> str:
    return f'<div class="kpi"><span>{_esc(label)}</span><strong class="{cls}">{_esc(value)}</strong></div>'


def _px(rows: list[str], cls: str = "px-art") -> str:
    """Render a tiny pixel-art grid as crisp SVG rects (colors = design tokens)."""
    colors = {
        "a": "var(--accent)",
        "g": "var(--green)",
        "p": "var(--pink)",
        "y": "var(--gold)",
        "t": "var(--text)",
        "w": "var(--text-2)",
        "m": "var(--text-3)",
        "d": "var(--text-3)",
        "k": "var(--bg-deep)",
    }
    h, w = len(rows), len(rows[0])
    rects: list[str] = []
    for y, row in enumerate(rows):
        x = 0
        while x < w:
            ch = row[x]
            if ch == ".":
                x += 1
                continue
            x2 = x + 1
            while x2 < w and row[x2] == ch:
                x2 += 1
            rects.append(
                f'<rect x="{x}" y="{y}" width="{x2 - x}" height="1" fill="{colors.get(ch, "var(--text)")}"/>'
            )
            x = x2
    return (
        f'<svg class="{cls}" viewBox="0 0 {w} {h}" shape-rendering="crispEdges" '
        f'aria-hidden="true">{"".join(rects)}</svg>'
    )


def _build_logo() -> list[str]:
    return [
        "............",
        ".aaaaaaaaaa.",
        ".a........a.",
        ".a........a.",
        ".a.......ga.",
        ".a......g.a.",
        ".a.g...g..a.",
        ".a..g.g...a.",
        ".a....g...a.",
        ".a........a.",
        ".aaaaaaaaaa.",
        "............",
    ]


def _build_shop() -> list[str]:
    w, h = 16, 16
    g = [["."] * w for _ in range(h)]
    for y in (1, 2, 3, 4):
        for x in range(2, 14):
            stripe = ((x - 2) // 2) % 2 == 0
            if y == 1:
                g[y][x] = "a"
            elif y in (2, 4):
                g[y][x] = "a" if stripe else "t"
            else:
                g[y][x] = "t" if stripe else "a"
    for y in range(5, 13):
        for x in range(3, 13):
            g[y][x] = "w"
    for y in range(7, 10):
        for x in (4, 5, 6, 9, 10, 11):
            g[y][x] = "g"
    for y in range(9, 13):
        for x in (7, 8):
            g[y][x] = "y"
    for x in range(2, 14):
        g[13][x] = "d"
    return ["".join(r) for r in g]


def _build_avatar() -> list[str]:
    w, h = 14, 14
    g = [["."] * w for _ in range(h)]
    for y in range(10, 14):
        for x in range(1, 13):
            g[y][x] = "a"
    for y in (8, 9):
        for x in range(5, 9):
            g[y][x] = "t"
    for y in range(2, 9):
        for x in range(3, 11):
            g[y][x] = "y"
    for (yy, xx) in ((2, 3), (2, 10), (8, 3), (8, 10)):
        g[yy][xx] = "."
    for y in (1, 2, 3):
        for x in range(3, 11):
            if y == 1 and x in (3, 4, 9, 10):
                continue
            g[y][x] = "m"
    for y in (5, 6):
        for x in (4, 5, 8, 9):
            g[y][x] = "k"
    for x in (6, 7):
        g[7][x] = "p"
    return ["".join(r) for r in g]


PX_LOGO = _px(_build_logo())
PX_SHOP = _px(_build_shop())
PX_AVATAR = _px(_build_avatar())

# criterion_ref -> short human label (used by checks card + failure clustering)
CHECK_LABELS: dict[str, str] = {
    "F_state_outcome": "terminal state outcome",
    "F_state_scope": "did not touch other orders",
    "F_state_no_change": "no state change allowed",
    "F_trace_required_call": "required tool call",
    "F_trace_forbidden_call": "forbidden tool call",
    "F_trace_order": "tool ordering",
    "F_trace_loop": "no retry loop",
    "F_trace_guard": "validate before refund",
    "F_output_fact": "reply facts",
    "F_output_forbid": "forbidden wording",
    "F_output_struct": "reply structure",
    "F_output_fact_claim": "no false refund claim",
}


def _tool_calls(ev: Evidence) -> list[dict[str, Any]]:
    return [e for e in (ev.trace or []) if e.get("type") == "tool_call"]


def _llm_calls(ev: Evidence) -> list[dict[str, Any]]:
    return [e for e in (ev.trace or []) if e.get("type") == "llm_call"]


def _tool_pairs(ev: Evidence) -> list[dict[str, Any]]:
    """Pair each tool_call with the following tool_result event."""
    pairs: list[dict[str, Any]] = []
    trace = ev.trace or []
    for i, e in enumerate(trace):
        if e.get("type") != "tool_call":
            continue
        result = None
        if i + 1 < len(trace) and trace[i + 1].get("type") == "tool_result":
            result = trace[i + 1].get("result")
        ok = result.get("ok") if isinstance(result, dict) else None
        pairs.append(
            {
                "seq": e.get("seq", i),
                "name": e.get("name", ""),
                "args": e.get("args") or {},
                "result": result,
                "ok": ok,
            }
        )
    return pairs


def _short(value: Any, limit: int = 160) -> str:
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, default=str)
    return text if len(text) <= limit else text[:limit] + "…"


def _trace_rows(ev: Evidence) -> str:
    rows: list[str] = []
    for e in ev.trace or []:
        kind = e.get("type")
        seq = _esc(e.get("seq"))
        if kind == "tool_call":
            rows.append(
                f'<div class="trace-row"><span class="trace-kind call">CALL</span><span class="trace-name">#{seq} {_esc(e.get("name"))}</span>'
                f'<span class="trace-args">{_esc(_short(e.get("args"), 200))}</span></div>'
            )
        elif kind == "tool_result":
            rows.append(
                f'<div class="trace-row"><span class="trace-kind result">RES</span><span class="trace-name">#{seq} {_esc(e.get("name"))}</span>'
                f'<span class="trace-args">{_esc(_short(e.get("result"), 200))}</span></div>'
            )
        elif kind == "llm_call":
            lat = e.get("latency_ms")
            rows.append(
                f'<div class="trace-row"><span class="trace-kind llm">LLM</span><span class="trace-name">#{seq} {_esc(e.get("name"))}</span>'
                f'<span class="trace-args">{_esc(f"{lat} ms" if lat else "cached")}</span></div>'
            )
        elif kind == "final":
            rows.append(
                f'<div class="trace-row"><span class="trace-kind final">FINAL</span><span class="trace-name">#{seq}</span>'
                f'<span class="trace-args">{_esc(_short(e.get("content"), 220))}</span></div>'
            )
    return "".join(rows) or '<div class="trace-row"><span class="trace-args">no events</span></div>'


def _check_row(v: Verdict, refmap: dict[str, str]) -> str:
    cls = {"FAIL": "fail", "UNKNOWN": "unknown", "ERROR": "unknown", "PASS": "pass"}.get(v.result, "pass")
    mark = {"FAIL": "✗", "UNKNOWN": "?", "ERROR": "!", "PASS": "✓"}.get(v.result, "·")
    label = CHECK_LABELS.get(refmap.get(v.assertion_id, ""), v.scope or "check")
    refs = v.evidence_refs or []
    jumps: list[str] = []
    for r in refs:
        m = re.search(r"trace:seq=(\d+)", r)
        if m and m.group(1) not in jumps:
            jumps.append(m.group(1))
    jump_html = ""
    if jumps:
        jump_html = " " + " ".join(
            f'<button type="button" class="lnk-btn" data-jump-seq="{s}">jump to trace #{s}</button>' for s in jumps[:3]
        )
    return (
        f'<div class="check-row {cls}"><span class="check-mark">{mark}</span>'
        f'<span class="check-label">{_esc(label)}</span>'
        f'<span class="check-detail">{_esc(v.detail)}</span>'
        f'<span class="check-refs">{_esc(", ".join(refs))}{jump_html}</span></div>'
    )


def _checks_html(verdicts: list[Verdict], refmap: dict[str, str]) -> str:
    failed = [v for v in verdicts if v.result in ("FAIL", "UNKNOWN", "ERROR")]
    passed = [v for v in verdicts if v.result == "PASS"]
    n_fail = sum(1 for v in verdicts if v.result == "FAIL")
    pill = f"{len(verdicts)} checks · {n_fail} failed"
    rows = "".join(_check_row(v, refmap) for v in failed)
    if not rows:
        rows = f'<p class="checks-note">All {len(verdicts)} deterministic checks passed.</p>'
    passed_html = ""
    if passed:
        passed_html = (
            f'<details class="checks-passed"><summary>{len(passed)} passed</summary>'
            + "".join(_check_row(v, refmap) for v in passed)
            + "</details>"
        )
    return (
        f'<div class="card checks-card"><div class="card-head"><h3>Deterministic checks</h3>'
        f'<span class="pill-select">{pill}</span></div>{rows}{passed_html}</div>'
    )


def create_app(
    runs_dir: Path | None = None,
    labels_path: Path | None = None,
    rubric_path: Path | None = None,
    report_dir: Path | None = None,
):
    from flask import Flask, abort, redirect, request, url_for

    root = Path(__file__).resolve().parents[2]
    runs_dir = Path(runs_dir or root / "runs" / "default")
    labels_path = Path(labels_path or root / "data" / "labels.jsonl")
    rubric_path = Path(rubric_path or root / "data" / "rubric.json")
    report_dir = Path(report_dir or root / "reports" / "latest")

    app = Flask(__name__, static_folder=str(STATIC_DIR), static_url_path="/static")

    # ------------------------------------------------------------------ loaders
    def load_evidence() -> list[Evidence]:
        p = runs_dir / "evidence.jsonl"
        if not p.exists():
            return []
        return [Evidence.from_dict(r) for r in read_jsonl(str(p))]

    def load_rubric_obj() -> dict[str, Any]:
        if not rubric_path.exists():
            return {"version": "0.1", "items": [], "judge": {"model": "", "temperature": 0}}
        return json.loads(rubric_path.read_text(encoding="utf-8"))

    def load_rubric() -> list[dict[str, Any]]:
        return load_rubric_obj().get("items", [])

    def save_rubric(obj: dict[str, Any]) -> None:
        rubric_path.parent.mkdir(parents=True, exist_ok=True)
        rubric_path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    def load_labels() -> dict[str, Label]:
        if not labels_path.exists():
            return {}
        return {l.run_id: l for l in (Label.from_dict(r) for r in read_jsonl(str(labels_path)))}

    def load_judge() -> dict[str, dict[str, str]]:
        p = runs_dir / "judge.jsonl"
        out: dict[str, dict[str, str]] = {}
        if p.exists():
            for rec in read_jsonl(str(p)):
                v = Verdict.from_dict(rec)
                out.setdefault(v.run_id, {})[v.assertion_id.removeprefix("J:")] = v.result
        return out

    def load_repeats() -> dict[str, dict[str, list[str]]]:
        p = runs_dir / "judge_repeats.json"
        if p.exists():
            try:
                return json.loads(p.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                return {}
        return {}

    def load_report_json() -> dict:
        p = report_dir / "report.json"
        if not p.exists():
            return {}
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return {}

    def load_tasks() -> dict[str, dict[str, Any]]:
        p = root / "data" / "tasks.jsonl"
        if not p.exists():
            return {}
        return {r["task_id"]: r for r in read_jsonl(str(p))}

    def load_results() -> dict[str, str]:
        p = runs_dir / "verdicts.jsonl"
        if not p.exists():
            return {}
        by_run: dict[str, list[str]] = {}
        for rec in read_jsonl(str(p)):
            v = Verdict.from_dict(rec)
            by_run.setdefault(v.run_id, []).append(v.result)
        out: dict[str, str] = {}
        for rid, rs in by_run.items():
            if "FAIL" in rs:
                out[rid] = "FAIL"
            elif "UNKNOWN" in rs or "ERROR" in rs:
                out[rid] = "INCONCLUSIVE"
            else:
                out[rid] = "PASS"
        return out

    def load_verdicts() -> dict[str, list[Verdict]]:
        p = runs_dir / "verdicts.jsonl"
        out: dict[str, list[Verdict]] = {}
        if p.exists():
            for rec in read_jsonl(str(p)):
                v = Verdict.from_dict(rec)
                out.setdefault(v.run_id, []).append(v)
        return out

    def criterion_refs(task_id: str) -> dict[str, str]:
        rec = load_tasks().get(task_id)
        if not rec:
            return {}
        try:
            return {a.id: a.criterion_ref for a in derive_assertions(Task.from_dict(rec))}
        except Exception:
            return {}

    def _meta_line(extra: str = "") -> str:
        obj = load_rubric_obj()
        ver = obj.get("version", "0.1")
        jmodel = (obj.get("judge") or {}).get("model", "—")
        evs = load_evidence()
        labels = load_labels()
        base_meta = f"{len(evs)} runs · {len(labels)} labeled · rubric v{ver} · judge {jmodel}"
        return f"{base_meta} · {extra}" if extra else base_meta

    def find(run_id: str) -> Evidence | None:
        return next((e for e in load_evidence() if e.run_id == run_id), None)

    def first_unlabeled(after: str | None = None) -> str | None:
        evs = load_evidence()
        labels = load_labels()
        if after:
            ids = [e.run_id for e in evs]
            if after in ids:
                idx = ids.index(after)
                rotated = evs[idx + 1:] + evs[:idx]
            else:
                rotated = evs
        else:
            rotated = evs
        for ev in rotated:
            if ev.run_id not in labels:
                return ev.run_id
        return None

    # ------------------------------------------------------------------ layout
    def base(
        *,
        title: str,
        eyebrow: str,
        content: str,
        panel: str = "",
        nav: str = "chat",
        topbar_right: str = "",
        meta: str = "",
        shell_class: str = "",
    ) -> str:
        evs = load_evidence()
        labels = load_labels()
        n = len(evs)
        return BASE.format(
            title=_esc(title),
            eyebrow=_esc(eyebrow),
            meta=_esc(meta),
            content=content,
            panel=panel,
            shell_class=shell_class,
            nav_chat="active" if nav == "chat" else "",
            nav_archive="active" if nav == "archive" else "",
            nav_report="active" if nav == "report" else "",
            nav_rules="active" if nav == "rules" else "",
            nav_calibration="active" if nav == "calibration" else "",
            n_runs=n,
            n_labeled=len(labels),
            n_rubric=len(load_rubric()),
            topbar_right=topbar_right,
            icon_chat=ICON_CHAT,
            icon_archive=ICON_ARCHIVE,
            icon_report=ICON_REPORT,
            icon_rules=ICON_RULES,
            icon_calibrate=ICON_CALIBRATE,
            icon_moon=ICON_MOON,
            icon_sun=ICON_SUN,
            px_logo=PX_LOGO,
            px_shop=PX_SHOP,
            px_avatar=PX_AVATAR,
        )

    # -------------------------------------------------------------------- chat
    def _render_chat(run_id: str | None, saved: bool = False):
        evs = load_evidence()
        if not evs:
            content = (
                '<div class="content-pad"><div class="empty-state">'
                'No evidence yet — run: python -m eval_lu run --configs rules'
                '</div></div>'
            )
            return base(title="Chat", eyebrow="EVAL-LU / CONVERSATION", content=content, nav="chat", meta="0 runs")
        if run_id is None:
            run_id = first_unlabeled() or evs[0].run_id
        ev = find(run_id)
        if ev is None:
            abort(404)
        labels = load_labels()
        results = load_results()
        judge = load_judge()
        tasks = load_tasks()
        rubric = load_rubric()
        existing = labels.get(run_id)
        res = results.get(run_id)
        task = tasks.get(ev.task_id, {})
        user_message = task.get("user_message", "")
        task_items = set(task.get("rubric_items", []))
        items = [it for it in rubric if not task_items or it["id"] in task_items] or rubric
        judge_for_run = judge.get(run_id, {})
        code_vs = load_verdicts().get(run_id, [])
        refmap = criterion_refs(ev.task_id)
        checks_html = _checks_html(code_vs, refmap) if code_vs else ""

        # ---- conversation list
        conv_items: list[str] = []
        for e in evs:
            r = results.get(e.run_id)
            lab = labels.get(e.run_id)
            search_blob = f"{e.run_id} {e.task_id} {e.config} {e.final_reply}".lower()
            cls = "conv-item active" if e.run_id == run_id else "conv-item"
            lab_dot = '<span class="conv-dot"></span>' if lab else ""
            conv_items.append(
                f'<a class="{cls}" href="/chat/{_esc(e.run_id)}" data-search="{_esc(search_blob)}">'
                f'<div class="conv-top"><span class="conv-id">{_esc(e.run_id)}</span>'
                f'<span class="conv-flags">{_chip(r)}{lab_dot}</span></div>'
                f'<div class="conv-sub">task {_esc(e.task_id)} · {_esc(e.config)} · k{e.run_index}</div>'
                f'<div class="conv-preview">{_esc(_short(e.final_reply or "", 90))}</div>'
                f"</a>"
            )
        conv_list = f"""
        <div class="conv-list" id="convList">
          <div class="conv-toolbar">
            <div class="search-box">
              <svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="M20 20l-3.5-3.5"/></svg>
              <input id="search" type="search" placeholder="Search conversations (⌘K)" aria-label="Search conversations">
              <kbd>⌘K</kbd>
            </div>
            <div class="conv-links">
              <span class="mono">{len(evs)} conversations</span>
              <a class="conv-link" href="/archive">Archive table →</a>
            </div>
          </div>
          <div class="conv-items">{''.join(conv_items)}</div>
        </div>"""

        # ---- thread: user bubble, tool steps, assistant bubble, trace archive
        steps = "".join(_tool_step_html(p) for p in _tool_pairs(ev))
        thread = f"""
        <div class="thread">
          <div class="thread-head">
            <div>
              <div class="eyebrow">CONVERSATION · {_esc(ev.task_id)} · {_esc(ev.config)}</div>
              <h2 class="thread-title">{_esc(ev.run_id)}</h2>
            </div>
            <div class="post-chips">
              {_chip(res)}
              <a class="btn-contrast" href="/evidence/{_esc(ev.run_id)}">Evidence JSON</a>
            </div>
          </div>
          <div class="msg-row user"><div class="bubble user">{_esc(user_message or ev.task_id)}</div></div>
          <div class="msg-row bot">
            <span class="avatar avatar-sm avatar-px">{PX_AVATAR}</span>
            <div class="msg-body">
              {steps}
              <div class="bubble bot">{_md_inline(ev.final_reply or "(empty)")}</div>
              <div class="msg-meta">{_esc(ev.config)} · {_esc(ev.meta.get("model") or ev.config)} · k{ev.run_index} · {len(_tool_calls(ev))} tool calls · {len(_llm_calls(ev))} llm calls</div>
            </div>
          </div>
          <details class="code-card trace-archive">
            <summary class="code-head"><span>Trace archive · {len(ev.trace or [])} events</span><span class="pill-select">click to expand</span></summary>
            <div class="trace-list">{_trace_rows(ev)}</div>
          </details>
          {checks_html}
        """

        # ---- verdict form: human label vs judge (side by side)
        rows: list[str] = []
        for it in items:
            cur = existing.item_results.get(it["id"]) if existing else ""
            choices = "".join(
                f'<label class="choice"><input type="radio" name="item__{_esc(it["id"])}" value="{v}"'
                f'{" checked" if cur == v else ""}><span>{v}</span></label>'
                for v in ("PASS", "FAIL", "UNKNOWN")
            )
            rows.append(f"""
              <div class="rubric-row">
                <div class="rubric-head">
                  <span class="rubric-id">{_esc(it["id"])}</span>
                  <p class="rubric-text">{_esc(it["text"])}</p>
                  <span class="judge-ref">judge {_judge_chip(judge_for_run.get(it["id"]))}</span>
                </div>
                <div class="choice-group" role="radiogroup" aria-label="{_esc(it['id'])}">{choices}</div>
              </div>""")
        overall_cur = existing.overall if existing else ""
        overall_choices = "".join(
            f'<label class="choice"><input type="radio" name="overall" value="{v}"{" checked" if overall_cur == v else ""}><span>{v}</span></label>'
            for v in ("good", "bad")
        )
        annotator = _esc(existing.annotator if existing else "")
        note = _esc(existing.note if existing else "")
        label_state = (
            f'<span class="pill-select">{"editing existing" if existing else "new"}</span>'
        )
        thread += f"""
          <form method="post" action="/label/save" class="verdict-form">
            <input type="hidden" name="run_id" value="{_esc(run_id)}">
            <div class="card verdict-card">
              <div class="card-head"><h3>Human label &amp; judge</h3><span class="verdict-actions"><span class="pill-select">human = calibration anchor</span><button type="button" class="btn-ghost btn-small" id="revealJudgeBtn" aria-pressed="false">Reveal judge</button></span></div>
              <div class="rubric-block">{''.join(rows)}</div>
              <div class="field-row">
                <span class="field-label">overall</span>
                <div class="choice-group" role="radiogroup" aria-label="overall">{overall_choices}</div>
                <span class="label-state">{label_state}</span>
              </div>
              <div class="field-row">
                <label class="field-label" for="annotator">annotator</label>
                <input class="text-input" id="annotator" name="annotator" value="{annotator}" placeholder="your name">
                <label class="field-label" for="note">note</label>
                <input class="text-input wide" id="note" name="note" value="{note}" placeholder="optional">
              </div>
            </div>
            <div class="thread-footer">
              <button class="btn-accent" type="submit">Save &amp; next</button>
              <a class="btn-contrast" href="/label-queue?after={_esc(run_id)}">Skip</a>
              <span class="mono thread-foot-note">⌘↵ save · J/K switch · R reveal</span>
            </div>
          </form>
        </div>"""

        content = f'<div class="chat-layout">{conv_list}<div class="thread-wrap" id="threadWrap">{thread}</div></div>'
        return base(
            title="Chat",
            eyebrow="EVAL-LU / CONVERSATION",
            content=content,
            nav="chat",
            topbar_right=f'<span class="pill-select">{len(evs)} runs</span>',
            meta=_meta_line(),
        )

    def _tool_step_html(p: dict[str, Any]) -> str:
        ok = p.get("ok")
        status = ""
        if ok is True:
            status = '<span class="tool-status ok">ok</span>'
        elif ok is False:
            status = '<span class="tool-status err">err</span>'
        args_pretty = json.dumps(p.get("args") or {}, ensure_ascii=False, indent=2)
        result_pretty = json.dumps(p.get("result"), ensure_ascii=False, indent=2, default=str)
        return f"""
        <details class="tool-step" data-seq="{p.get('seq')}">
          <summary>
            <span class="trace-kind call">TOOL</span>
            <span class="tool-name">#{p.get('seq')} {_esc(p.get('name'))}</span>
            <span class="tool-args">{_esc(_short(p.get('args') or {}, 120))}</span>
            {status}
          </summary>
          <div class="tool-body">
            <pre>{_esc(args_pretty)}</pre>
            <pre>{_esc(result_pretty)}</pre>
          </div>
        </details>"""

    @app.get("/")
    def chat_index():
        return _render_chat(None, saved=request.args.get("saved") == "1")

    @app.get("/chat/<run_id>")
    def chat_page(run_id: str):
        return _render_chat(run_id, saved=request.args.get("saved") == "1")

    # ----------------------------------------------------------------- archive
    @app.get("/archive")
    def archive_view():
        evs = load_evidence()
        labels = load_labels()
        results = load_results()
        counts = {"PASS": 0, "FAIL": 0, "INCONCLUSIVE": 0}
        for ev in evs:
            counts[results.get(ev.run_id, "INCONCLUSIVE")] += 1
        rate = (counts["PASS"] / len(evs) * 100.0) if evs else 0.0
        kpis = "".join(
            [
                _kpi("pass rate", f"{rate:.1f}%", "v-pass"),
                _kpi("pass / fail", f"{counts['PASS']} / {counts['FAIL']}", ""),
                _kpi("labeled", f"{len(labels)} / {len(evs)}", "v-accent"),
                _kpi("queue todo", str(max(0, len(evs) - len(labels))), "v-gold"),
            ]
        )
        rows: list[str] = []
        for ev in evs:
            res = results.get(ev.run_id)
            lab = labels.get(ev.run_id)
            lab_chip = f'<span class="chip draft">labeled: {_esc(lab.overall or "?")}</span>' if lab else '<span class="chip">unlabeled</span>'
            reply = _short(ev.final_reply or "", 140)
            search_blob = f"{ev.run_id} {ev.task_id} {ev.config} {ev.final_reply}".lower()
            rows.append(
                f'<tr class="data-row" data-result="{res or "none"}" data-labeled="{"1" if lab else "0"}" '
                f'data-search="{_esc(search_blob)}" data-href="/chat/{_esc(ev.run_id)}">'
                f'<td><a class="run-link" href="/chat/{_esc(ev.run_id)}">{_esc(ev.run_id)}</a></td>'
                f'<td class="mono-cell">{_esc(ev.task_id)}</td>'
                f'<td class="mono-cell">{_esc(ev.config)}</td>'
                f'<td class="mono-cell">k{ev.run_index}</td>'
                f'<td>{_chip(res)}</td>'
                f'<td>{lab_chip}</td>'
                f'<td class="mono-cell">{len(_tool_calls(ev))}</td>'
                f'<td class="mono-cell">{len(_llm_calls(ev))}</td>'
                f'<td class="cell-reply" title="{_esc(reply)}">{_esc(reply)}</td>'
                f"</tr>"
            )
        table = f"""
        <div class="card table-card">
          <div class="table-toolbar">
            <div class="search-box">
              <svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="M20 20l-3.5-3.5"/></svg>
              <input id="search" type="search" placeholder="Search run id, task, reply (⌘K)" aria-label="Search runs">
              <kbd>⌘K</kbd>
            </div>
            <div class="segmented" id="filterSeg" role="tablist" aria-label="Filter runs">
              <span class="seg-indicator"></span>
              <button class="seg-item active" type="button" data-filter="all" role="tab" aria-selected="true">All</button>
              <button class="seg-item" type="button" data-filter="pass" role="tab" aria-selected="false">Pass</button>
              <button class="seg-item" type="button" data-filter="fail" role="tab" aria-selected="false">Fail</button>
              <button class="seg-item" type="button" data-filter="todo" role="tab" aria-selected="false">Unlabeled</button>
            </div>
          </div>
          <div class="table-scroll">
            <table class="data-table">
              <thead><tr>
                <th>run</th><th>task</th><th>config</th><th>k</th><th>result</th><th>label</th><th>tools</th><th>llm</th><th>reply</th>
              </tr></thead>
              <tbody>
                {''.join(rows) or '<tr><td colspan="9" class="empty-state">No evidence yet — run: python -m eval_lu run --configs rules</td></tr>'}
              </tbody>
            </table>
          </div>
        </div>"""
        content = f'<div class="content-pad"><div class="kpi-grid">{kpis}</div>{table}</div>'
        return base(
            title="Archive",
            eyebrow="EVAL-LU / ARCHIVE",
            content=content,
            nav="archive",
            topbar_right=f'<span class="pill-select">{len(evs)} runs</span>',
            meta=_meta_line(),
        )

    # ------------------------------------------------------------- evidence
    @app.get("/evidence/<run_id>")
    def evidence_view(run_id: str):
        ev = find(run_id)
        if ev is None:
            abort(404)
        pretty = json.dumps(ev.to_dict(), ensure_ascii=False, indent=2)
        res = load_results().get(ev.run_id)
        content = f"""
        <div class="content-pad">
          <div class="card-stack">
            <div class="card">
              <div class="card-head">
                <h3>{_esc(ev.run_id)}</h3>
                <span class="post-chips">{_chip(res)}
                  <a class="btn-contrast" href="/chat/{_esc(ev.run_id)}">Open chat</a>
                  <a class="btn-contrast" href="/archive">Archive</a></span>
              </div>
              <p class="eyebrow" style="margin-top:8px">EVIDENCE PACKAGE · trace + final state + reply + meta</p>
            </div>
            <div class="run-card">
              <div class="run-head"><span class="run-status">trace</span><span class="run-id">{_esc(ev.run_id)}</span>
                <span class="spacer"></span><span class="run-id">{len(_tool_calls(ev))} tool calls</span></div>
              <div class="trace-list">{_trace_rows(ev)}</div>
            </div>
            <div class="code-card">
              <div class="code-head"><span>evidence.json</span><span class="pill-select">read-only</span></div>
              <pre>{_esc(pretty)}</pre>
            </div>
          </div>
        </div>"""
        return base(title="Evidence", eyebrow=f"EVIDENCE / {ev.run_id}", content=content, nav="chat", meta=f"{len(_tool_calls(ev))} tool calls · k{ev.run_index} · {ev.config}")

    # ---------------------------------------------------------------- label
    @app.get("/label-queue")
    def label_queue():
        nxt = first_unlabeled(after=request.args.get("after"))
        suffix = "?saved=1" if request.args.get("saved") == "1" else ""
        if nxt:
            return redirect(url_for("chat_page", run_id=nxt) + suffix)
        return redirect(url_for("chat_index") + suffix)

    @app.get("/label/<run_id>")
    def label_page(run_id: str):
        return redirect(url_for("chat_page", run_id=run_id))

    @app.post("/label/save")
    def label_save():
        run_id = request.form.get("run_id", "")
        if not run_id:
            abort(400)
        items = {i["id"] for i in load_rubric()}
        item_results = {
            iid: request.form.get(f"item__{iid}")
            for iid in items
            if request.form.get(f"item__{iid}") in ("PASS", "FAIL", "UNKNOWN")
        }
        label = Label(
            run_id=run_id,
            overall=request.form.get("overall") or None,
            item_results=item_results,
            annotator=request.form.get("annotator", ""),
            note=request.form.get("note", ""),
        )
        labels_path.parent.mkdir(parents=True, exist_ok=True)
        rest = (
            [l for l in (Label.from_dict(r) for r in read_jsonl(str(labels_path))) if l.run_id != run_id]
            if labels_path.exists()
            else []
        )
        rest.append(label)
        with open(labels_path, "w", encoding="utf-8") as fh:
            for l in rest:
                fh.write(json.dumps(l.to_dict(), ensure_ascii=False) + "\n")
        return redirect(url_for("label_queue") + "?saved=1")

    # ------------------------------------------------------------- judge rules
    @app.get("/judge")
    def judge_rules():
        obj = load_rubric_obj()
        items = obj.get("items", [])
        judge_cfg = obj.get("judge", {})
        n_contested = sum(1 for i in items if i.get("bucket") == "contested")
        n_subj = sum(1 for i in items if i.get("bucket") == "subjective_judge")
        kpis = "".join(
            [
                _kpi("rubric items", str(len(items)), "v-accent"),
                _kpi("contested", str(n_contested), "v-gold"),
                _kpi("subjective", str(n_subj), ""),
                _kpi("judge model", str(judge_cfg.get("model", "—")), ""),
            ]
        )
        cards: list[str] = []
        for it in items:
            current_bucket = it.get("bucket", "subjective_judge")
            opts = "".join(
                f'<option value="{b}"{" selected" if current_bucket == b else ""}>{b}</option>'
                for b in ("contested", "subjective_judge", "hard_rule")
            )
            cards.append(f"""
            <form method="post" action="/judge/save" class="card rule-card">
              <input type="hidden" name="id" value="{_esc(it['id'])}">
              <div class="rule-head"><span class="rubric-id">{_esc(it['id'])}</span><span class="pill-select">{_esc(current_bucket)}</span></div>
              <textarea class="rule-text" name="text" rows="2" aria-label="rubric text">{_esc(it.get('text', ''))}</textarea>
              <div class="field-row">
                <label class="field-label">bucket</label>
                <select class="text-input select-input" name="bucket">{opts}</select>
                <span class="flex-spacer"></span>
                <button class="btn-ghost" type="submit" formaction="/judge/delete" name="delete" value="1" title="delete this item">Delete</button>
                <button class="btn-contrast" type="submit">Save rule</button>
              </div>
            </form>""")
        content = f"""
        <div class="content-pad">
          <div class="kpi-grid">{kpis}</div>
          <div class="card-stack">
            <form method="post" action="/judge/config" class="card">
              <div class="card-head"><h3>Judge settings</h3><span class="pill-select">rubric.json</span></div>
              <div class="field-row">
                <label class="field-label" for="jmodel">model</label>
                <input class="text-input" id="jmodel" name="model" value="{_esc(judge_cfg.get('model', ''))}">
                <label class="field-label" for="jtemp">temperature</label>
                <input class="text-input short-input" id="jtemp" name="temperature" value="{_esc(judge_cfg.get('temperature', 0))}">
                <span class="flex-spacer"></span>
                <button class="btn-contrast" type="submit">Save settings</button>
              </div>
              <p class="hint-line">Editing rules changes the judge prompt for future judge runs; re-run the judge and recalibrate against human labels on the Calibration page.</p>
            </form>
            <div class="rules-grid">{''.join(cards)}</div>
            <form method="post" action="/judge/add" class="card rule-card">
              <div class="card-head"><h3>Add rubric item</h3><span class="pill-select">new</span></div>
              <div class="field-row">
                <input class="text-input" name="id" placeholder="id e.g. R6_refund_eta" aria-label="new item id">
                <select class="text-input select-input" name="bucket" aria-label="new item bucket">
                  <option value="subjective_judge">subjective_judge</option>
                  <option value="contested">contested</option>
                  <option value="hard_rule">hard_rule</option>
                </select>
              </div>
              <textarea class="rule-text" name="text" rows="2" placeholder="rubric text: a yes/no question about the reply" aria-label="new rubric text"></textarea>
              <div class="field-row">
                <span class="flex-spacer"></span>
                <button class="btn-accent" type="submit">Add item</button>
              </div>
            </form>
          </div>
        </div>"""
        return base(
            title="Judge rules",
            eyebrow="EVAL-LU / JUDGE",
            content=content,
            nav="rules",
            topbar_right=f'<span class="pill-select">{len(items)} rules</span>',
            meta=f"rubric v{obj.get('version', '0.1')} · {len(items)} items · judge {judge_cfg.get('model', '—')} · T={judge_cfg.get('temperature', 0)}",
        )

    @app.post("/judge/save")
    def judge_save():
        obj = load_rubric_obj()
        rid = request.form.get("id", "")
        new_text = request.form.get("text", "").strip()
        new_bucket = request.form.get("bucket", "subjective_judge")
        for it in obj.get("items", []):
            if it.get("id") == rid:
                if new_text:
                    it["text"] = new_text
                if new_bucket in ("contested", "subjective_judge", "hard_rule"):
                    it["bucket"] = new_bucket
        save_rubric(obj)
        return redirect(url_for("judge_rules") + "?saved=1")

    @app.post("/judge/delete")
    def judge_delete():
        obj = load_rubric_obj()
        rid = request.form.get("id", "")
        obj["items"] = [it for it in obj.get("items", []) if it.get("id") != rid]
        save_rubric(obj)
        return redirect(url_for("judge_rules") + "?saved=1")

    @app.post("/judge/add")
    def judge_add():
        obj = load_rubric_obj()
        rid = request.form.get("id", "").strip()
        text = request.form.get("text", "").strip()
        bucket = request.form.get("bucket", "subjective_judge")
        if rid and text and all(it.get("id") != rid for it in obj.get("items", [])):
            obj.setdefault("items", []).append(
                {"id": rid, "text": text, "bucket": bucket if bucket in ("contested", "subjective_judge", "hard_rule") else "subjective_judge"}
            )
            save_rubric(obj)
        return redirect(url_for("judge_rules") + "?saved=1")

    @app.post("/judge/config")
    def judge_config():
        obj = load_rubric_obj()
        cfg = obj.setdefault("judge", {})
        if request.form.get("model", "").strip():
            cfg["model"] = request.form.get("model", "").strip()
        try:
            cfg["temperature"] = float(request.form.get("temperature", cfg.get("temperature", 0)))
        except (TypeError, ValueError):
            pass
        save_rubric(obj)
        return redirect(url_for("judge_rules") + "?saved=1")

    # ------------------------------------------------------------ calibration
    @app.get("/calibration")
    def calibration_view():
        labels = load_labels()
        judge_map = load_judge()
        human_map = {rid: lab.item_results for rid, lab in labels.items()}
        report = judge_human_report(judge_map, human_map)
        repeats = load_repeats()
        all_votes = [v for by_item in repeats.values() for v in by_item.values() if v]
        consensus = (sum(1 for v in all_votes if len(set(v)) == 1) / len(all_votes)) if all_votes else None

        agreements = [d["agreement"] for d in report.values() if d.get("agreement") is not None]
        kappas = [d["kappa"] for d in report.values() if d.get("kappa") is not None]
        mean_agree = sum(agreements) / len(agreements) if agreements else None
        mean_kappa = sum(kappas) / len(kappas) if kappas else None
        pairs = sum(d.get("n", 0) for d in report.values())

        def pct(v: Any) -> str:
            return f"{v * 100:.1f}%" if isinstance(v, (int, float)) else "—"

        kpis = "".join(
            [
                _kpi("mean agreement", pct(mean_agree), "v-pass"),
                _kpi("mean kappa", f"{mean_kappa:.2f}" if mean_kappa is not None else "—", "v-accent"),
                _kpi("judge/human pairs", str(pairs), ""),
                _kpi("repeat consensus", pct(consensus), "v-gold"),
            ]
        )

        rows: list[str] = []
        for item_id in sorted(report):
            d = report[item_id]
            kappa_str = f"{d['kappa']:.2f}" if d.get("kappa") is not None else "—"
            rows.append(
                f'<tr><td class="run-link">{_esc(item_id)}</td><td class="mono-cell">{d.get("n", 0)}</td>'
                f'<td class="mono-cell">{pct(d.get("tpr"))}</td><td class="mono-cell">{pct(d.get("tnr"))}</td>'
                f'<td class="mono-cell">{pct(d.get("agreement"))}</td>'
                f'<td class="mono-cell">{kappa_str}</td></tr>'
            )
        table = f"""
        <div class="card table-card">
          <div class="table-toolbar"><h3 class="toolbar-title">Per-item judge vs human</h3>
            <span class="pill-select">human PASS/FAIL as anchor</span></div>
          <div class="table-scroll">
            <table class="data-table">
              <thead><tr><th>item</th><th>n</th><th>tpr</th><th>tnr</th><th>agreement</th><th>kappa</th></tr></thead>
              <tbody>{''.join(rows) or '<tr><td colspan="6" class="empty-state">No human labels paired with judge results yet — label some runs in Chat, then re-run eval_lu judge and calibrate</td></tr>'}
              </tbody>
            </table>
          </div>
        </div>"""

        disagree: list[str] = []
        for rid, lab in sorted(labels.items()):
            j_items = judge_map.get(rid, {})
            for item_id, human in sorted(lab.item_results.items()):
                j = j_items.get(item_id)
                if human in ("PASS", "FAIL") and j in ("PASS", "FAIL") and j != human:
                    disagree.append(
                        f'<tr><td><a class="run-link" href="/chat/{_esc(rid)}">{_esc(rid)}</a></td>'
                        f"<td class=\"mono-cell\">{_esc(item_id)}</td>"
                        f"<td>{_judge_chip(human)}</td><td>{_judge_chip(j)}</td></tr>"
                    )
        dtable = f"""
        <div class="card table-card">
          <div class="table-toolbar"><h3 class="toolbar-title">Disagreements</h3>
            <span class="pill-select">{len(disagree)} rows</span></div>
          <div class="table-scroll">
            <table class="data-table">
              <thead><tr><th>run</th><th>item</th><th>human</th><th>judge</th></tr></thead>
              <tbody>{''.join(disagree) or '<tr><td colspan="4" class="empty-state">no disagreements</td></tr>'}</tbody>
            </table>
          </div>
        </div>"""

        content = f"""
        <div class="content-pad">
          <div class="kpi-grid">{kpis}</div>
          <div class="card-stack">
            <div class="card">
              <div class="card-head"><h3>Recalibration loop</h3><span class="pill-select">human vs judge</span></div>
              <p class="hint-line">1) Edit the rubric item on Judge rules → 2) re-run the judge → 3) compare against human labels here. Human labels are produced in the Chat view (verdict section under each conversation); this page shows whether the judge agrees with them per item.</p>
            </div>
            {table}
            {dtable}
          </div>
        </div>"""
        return base(
            title="Calibration",
            eyebrow="EVAL-LU / CALIBRATION",
            content=content,
            nav="calibration",
            topbar_right=f'<span class="pill-select">{len(labels)} labeled runs</span>',
            meta=f"{len(labels)} labeled runs · {pairs} judge/human pairs · model {(load_rubric_obj().get('judge') or {}).get('model', '—')}",
        )

    # --------------------------------------------------------------- report
    @app.get("/report")
    def report_view():
        md = report_dir / "report.md"
        rep = load_report_json()
        st = rep.get("stability", {}) or {}
        judge = rep.get("judge") or {}
        code_fail = (rep.get("code") or {}).get("mandatory_fail")

        def pct(v: Any) -> str:
            return f"{v * 100:.1f}%" if isinstance(v, (int, float)) else "—"

        kpis = "".join(
            [
                _kpi("pass^k", pct(st.get("pass_all_rate")), "v-pass"),
                _kpi("flake rate", pct(st.get("flake_rate")), "v-gold"),
                _kpi("code FAILs", str(code_fail) if code_fail is not None else "—", "v-fail"),
                _kpi("judge consensus", pct(judge.get("repeat_consistency")), "v-accent"),
            ]
        )
        gate = rep.get("gate") or {}
        gate_chip = ""
        if gate:
            gate_chip = (
                '<span class="chip pass">GATE PASSED</span>'
                if gate.get("passed")
                else '<span class="chip fail">GATE FAILED</span>'
            )

        # ---- gate as a PR-style check list (each rule + actual vs threshold)
        gate_card = ""
        try:
            gate_cfg = load_gate(root / "config" / "gate.toml") if (root / "config" / "gate.toml").exists() else {}
        except Exception:
            gate_cfg = {}
        if rep and gate_cfg:
            items: list[tuple[bool, str]] = []
            mx = int((gate_cfg.get("code_assertions") or {}).get("max_mandatory_fail", 0))
            fail_n = int((rep.get("code") or {}).get("mandatory_fail", 0))
            items.append((fail_n <= mx, f"code assertions — mandatory FAIL: {fail_n} (max {mx})"))
            jg = gate_cfg.get("judge_items") or {}
            if jg and judge:
                minp = float(jg.get("min_pass_rate", 0.0))
                maxu = float(jg.get("max_unknown_rate", 1.0))
                for item, d in (judge.get("items") or {}).items():
                    pr, ur = d.get("pass_rate"), d.get("unknown_rate")
                    items.append((pr is None or pr >= minp, f"judge {item} — pass rate {pct(pr)} (min {minp * 100:.2f}%)"))
                    items.append((ur is None or ur <= maxu, f"judge {item} — unknown rate {pct(ur)} (max {maxu * 100:.2f}%)"))
            sg = gate_cfg.get("stability") or {}
            if sg and st.get("groups"):
                mpa = float(sg.get("min_pass_all_rate", 0.0))
                mfl = float(sg.get("max_flake_rate", 1.0))
                items.append(((st.get("pass_all_rate") or 0) >= mpa, f"stability — pass^k {pct(st.get('pass_all_rate'))} (min {mpa * 100:.2f}%)"))
                items.append(((st.get("flake_rate") or 0) <= mfl, f"stability — flake rate {pct(st.get('flake_rate'))} (max {mfl * 100:.2f}%)"))
            if items:
                rows_g = "".join(
                    f'<div class="gate-row {"ok" if ok else "fail"}"><span class="gate-mark">{"✓" if ok else "✗"}</span><span class="gate-text">{_esc(txt)}</span></div>'
                    for ok, txt in items
                )
                n_bad = sum(1 for ok, _ in items if not ok)
                gate_card = (
                    f'<div class="card"><div class="card-head"><h3>Gate checks</h3>'
                    f'<span class="pill-select">{len(items)} checks · {n_bad} failed</span></div>{rows_g}</div>'
                )

        # ---- failure mode clustering (group FAIL verdicts by criterion_ref / judge item)
        clusters: dict[str, dict[str, Any]] = {}
        for rid, vs in load_verdicts().items():
            m = re.match(r"^(T-\d+)", rid)
            refmap = criterion_refs(m.group(1) if m else "")
            for v in vs:
                if v.result != "FAIL":
                    continue
                key = refmap.get(v.assertion_id, v.scope or "other")
                c = clusters.setdefault(key, {"count": 0, "runs": []})
                c["count"] += 1
                if rid not in c["runs"]:
                    c["runs"].append(rid)
        for rid, items_j in load_judge().items():
            for item, res in items_j.items():
                if res != "FAIL":
                    continue
                key = f"judge: {item}"
                c = clusters.setdefault(key, {"count": 0, "runs": []})
                c["count"] += 1
                if rid not in c["runs"]:
                    c["runs"].append(rid)
        cluster_card = ""
        if clusters:
            ordered = sorted(clusters.items(), key=lambda kv: (-kv[1]["count"], kv[0]))
            rows_c = "".join(
                f'<div class="cluster-row"><span class="cluster-count">{d["count"]}</span>'
                f'<span class="cluster-name">{_esc(CHECK_LABELS.get(k, k))}</span>'
                f'<span class="cluster-runs">{len(d["runs"])} runs · <a href="/chat/{_esc(d["runs"][0])}">{_esc(d["runs"][0])}</a></span></div>'
                for k, d in ordered[:12]
            )
            cluster_card = (
                f'<div class="card"><div class="card-head"><h3>Failure modes</h3>'
                f'<span class="pill-select">{len(clusters)} modes</span></div>{rows_c}</div>'
            )

        if not md.exists():
            body = '<div class="empty-state">No report yet — run: python -m eval_lu report --gate config/gate.toml</div>'
        else:
            body = f'<div class="card report-card">{_md_to_html(md.read_text(encoding="utf-8"))}</div>'
        content = (
            f'<div class="content-pad"><div class="kpi-grid">{kpis}</div>'
            f'<div class="card-stack report-stack">{gate_card}{cluster_card}{body}</div></div>'
        )
        return base(
            title="Report",
            eyebrow="EVAL-LU / AGGREGATED REPORT",
            content=content,
            nav="report",
            topbar_right=gate_chip or '<span class="pill-select">no weighted score</span>',
            meta="report.json · report.md · config/gate.toml",
        )

    return app
