"""Local Flask UI: runs table, split-view annotation, report dashboard.

Visual language follows the opencode-x-ui kit (tokens + components), while the
layout follows common LLM-eval platforms: sidebar nav + main work area, a
trace table for runs, and a split-screen annotation view (evidence | rubric).
"""
from __future__ import annotations

import html
import json
import re
from pathlib import Path
from typing import Any

from ..contracts import Evidence, Label, Verdict, read_jsonl

STATIC_DIR = Path(__file__).resolve().parent / "static"

ICON_RUNS = '<svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M4 6h16M4 12h16M4 18h10"/></svg>'
ICON_REPORT = '<svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M4 19V5M4 19h16M8 15v-4M12 15V8M16 15v-6"/></svg>'
ICON_TAG = '<svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M20 12l-8 8-8-8V4h8z"/><circle cx="9" cy="9" r="1"/></svg>'
ICON_MOON = '<svg class="icon icon-sm icon-moon" viewBox="0 0 24 24" aria-hidden="true"><path d="M20 14.5A8 8 0 019.5 4a8.5 8.5 0 1010.5 10.5z"/></svg>'
ICON_SUN = '<svg class="icon icon-sm icon-sun" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg>'

BASE = """<!doctype html>
<html lang="zh" data-theme="dark">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title} · Eval-Lu</title>
<script>
(function(){{try{{var t=localStorage.getItem('eval-lu-theme');if(t)document.documentElement.setAttribute('data-theme',t);}}catch(e){{}}}})();
</script>
<link rel="stylesheet" href="/static/tokens.css">
<link rel="stylesheet" href="/static/components.css">
<link rel="stylesheet" href="/static/app.css">
</head>
<body>
<div class="shell {shell_class}">
  <aside class="sidebar">
    <a class="brand" href="/">
      <span class="brand-mark">{px_logo}</span><span class="brand-name">Eval-Lu</span><span class="brand-badge">0.1</span>
    </a>
    <div class="workspace-card">
      <span class="workspace-avatar">{px_shop}</span>
      <div class="workspace-meta"><strong>电商售后域</strong><span class="mono">base · 6 tools</span></div>
      <svg class="icon chev" viewBox="0 0 24 24" aria-hidden="true"><path d="M8 10l4 4 4-4"/></svg>
    </div>
    <nav class="side-nav">
      <div class="nav-label">Evaluations</div>
      <a class="nav-item {nav_runs}" href="/">{icon_runs}<span>Runs</span><span class="nav-count">{n_runs}</span></a>
      <a class="nav-item {nav_queue}" href="/label-queue">{icon_tag}<span>Label queue</span><span class="nav-count">{n_todo}</span></a>
      <div class="nav-label">Insights</div>
      <a class="nav-item {nav_report}" href="/report">{icon_report}<span>Report</span></a>
    </nav>
    <div class="side-bottom">
      <div class="user-card">
        <span class="avatar avatar-sm avatar-px">{px_avatar}</span>
        <div class="user-meta"><strong>annotator</strong><span>{n_labeled} labeled / {n_runs}</span></div>
        <button class="icon-btn theme-btn" id="themeBtn" type="button" aria-label="切换主题">{icon_moon}{icon_sun}</button>
      </div>
    </div>
  </aside>
  <main class="main">
    <header class="topbar">
      <div class="mobile-brand"><span class="brand-mark">{px_logo}</span><span class="brand-name">Eval-Lu</span></div>
      <div class="page-title"><div class="eyebrow">{eyebrow}</div><h1>{title}</h1></div>
      <div class="topbar-right">{topbar_right}</div>
    </header>
    {content}
  </main>
  {panel}
</div>
<div id="toast" class="toast" role="status" aria-live="polite"></div>
<script src="/static/app.js"></script>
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


def _avatar(config: str) -> tuple[str, str]:
    if config.startswith("mutant"):
        return "avatar-ws", "M"
    return {
        "rules": ("avatar-oc", "R"),
        "strong": ("avatar-bot", "S"),
        "weak": ("avatar-l", "W"),
        "degraded": ("avatar-oc", "D"),
    }.get(config, ("avatar-ws", "A"))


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
    # 12x12 pixel check-mark inside a frame (layered evaluation)
    rows = [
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
    return rows


def _build_shop() -> list[str]:
    # 16x16 pixel storefront: striped awning, window, door, ground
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
    # 14x14 pixel person: dark hair, face, eyes, shirt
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


def _tool_calls(ev: Evidence) -> list[dict[str, Any]]:
    return [e for e in (ev.trace or []) if e.get("type") == "tool_call"]


def _llm_calls(ev: Evidence) -> list[dict[str, Any]]:
    return [e for e in (ev.trace or []) if e.get("type") == "llm_call"]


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

    def load_evidence() -> list[Evidence]:
        p = runs_dir / "evidence.jsonl"
        if not p.exists():
            return []
        return [Evidence.from_dict(r) for r in read_jsonl(str(p))]

    def load_rubric() -> list[dict[str, Any]]:
        if not rubric_path.exists():
            return []
        return json.loads(rubric_path.read_text(encoding="utf-8")).get("items", [])

    def load_labels() -> dict[str, Label]:
        if not labels_path.exists():
            return {}
        return {l.run_id: l for l in (Label.from_dict(r) for r in read_jsonl(str(labels_path)))}

    def load_formatted() -> dict[str, dict]:
        p = report_dir / "report.json"
        if not p.exists():
            return {}
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return {}

    def load_task_messages() -> dict[str, str]:
        p = root / "data" / "tasks.jsonl"
        if not p.exists():
            return {}
        return {r["task_id"]: r.get("user_message", "") for r in read_jsonl(str(p))}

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

    def find(run_id: str) -> Evidence | None:
        return next((e for e in load_evidence() if e.run_id == run_id), None)

    def base(
        *,
        title: str,
        eyebrow: str,
        content: str,
        panel: str = "",
        nav: str = "runs",
        topbar_right: str = "",
    ) -> str:
        evs = load_evidence()
        labels = load_labels()
        n = len(evs)
        todo = sum(1 for e in evs if e.run_id not in labels)
        return BASE.format(
            title=_esc(title),
            eyebrow=_esc(eyebrow),
            content=content,
            panel=panel,
            shell_class="with-panel" if panel else "",
            nav_runs="active" if nav == "runs" else "",
            nav_report="active" if nav == "report" else "",
            nav_queue="active" if nav == "queue" else "",
            n_runs=n,
            n_todo=todo,
            n_labeled=len(labels),
            topbar_right=topbar_right,
            icon_runs=ICON_RUNS,
            icon_report=ICON_REPORT,
            icon_tag=ICON_TAG,
            icon_moon=ICON_MOON,
            icon_sun=ICON_SUN,
            px_logo=PX_LOGO,
            px_shop=PX_SHOP,
            px_avatar=PX_AVATAR,
        )

    # ------------------------------------------------------------------ runs
    @app.get("/")
    def index():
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
            calls = _tool_calls(ev)
            reply = _short(ev.final_reply or "", 140)
            search_blob = f"{ev.run_id} {ev.task_id} {ev.config} {ev.final_reply}".lower()
            rows.append(
                f'<tr class="data-row" data-result="{res or "none"}" data-labeled="{"1" if lab else "0"}" '
                f'data-search="{_esc(search_blob)}" data-href="/label/{_esc(ev.run_id)}">'
                f'<td><a class="run-link" href="/label/{_esc(ev.run_id)}">{_esc(ev.run_id)}</a></td>'
                f'<td class="mono-cell">{_esc(ev.task_id)}</td>'
                f'<td class="mono-cell">{_esc(ev.config)}</td>'
                f'<td class="mono-cell">k{ev.run_index}</td>'
                f'<td>{_chip(res)}</td>'
                f'<td>{lab_chip}</td>'
                f'<td class="mono-cell">{len(calls)}</td>'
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
                {''.join(rows) or '<tr><td colspan="9" class="empty-state">no evidence yet · run <code class="inline">python -m eval_lu run --configs rules</code></td></tr>'}
              </tbody>
            </table>
          </div>
        </div>"""
        content = f'<div class="content-pad"><div class="kpi-grid">{kpis}</div>{table}</div>'
        return base(
            title="Runs",
            eyebrow="EVAL-LU / EVIDENCE",
            content=content,
            nav="runs",
            topbar_right=f'<span class="pill-select">{len(evs)} runs</span>',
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
                  <a class="btn-contrast" href="/label/{_esc(ev.run_id)}">Label this run</a>
                  <a class="btn-contrast" href="/">Back</a></span>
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
        return base(title="Evidence", eyebrow=f"EVIDENCE / {ev.run_id}", content=content, nav="runs")

    # ---------------------------------------------------------------- label
    @app.get("/label-queue")
    def label_queue():
        labels = load_labels()
        for ev in load_evidence():
            if ev.run_id not in labels:
                url = url_for("label_page", run_id=ev.run_id)
                if request.args.get("saved") == "1":
                    url += "?saved=1"
                return redirect(url)
        return redirect(url_for("index") + ("?saved=1" if request.args.get("saved") == "1" else ""))

    @app.get("/label/<run_id>")
    def label_page(run_id: str):
        ev = find(run_id)
        if ev is None:
            abort(404)
        items = load_rubric()
        labels = load_labels()
        existing = labels.get(run_id)
        results = load_results()
        res = results.get(run_id)
        user_message = load_task_messages().get(ev.task_id, "")
        evs = load_evidence()
        pos = next((i + 1 for i, e in enumerate(evs) if e.run_id == run_id), 1)
        total = len(evs)
        labeled_n = len(labels)
        pct = (labeled_n / total * 100.0) if total else 0.0
        state_pretty = json.dumps(ev.final_state, ensure_ascii=False, indent=2)

        item_rows: list[str] = []
        for it in items:
            cur = existing.item_results.get(it["id"]) if existing else ""
            choices = "".join(
                f'<label class="choice"><input type="radio" name="item__{_esc(it["id"])}" value="{v}"'
                f'{" checked" if cur == v else ""}><span>{v}</span></label>'
                for v in ("PASS", "FAIL", "UNKNOWN")
            )
            item_rows.append(f"""
              <div class="rubric-row">
                <div class="rubric-head"><span class="rubric-id">{_esc(it["id"])}</span><p class="rubric-text">{_esc(it["text"])}</p></div>
                <div class="choice-group" role="radiogroup" aria-label="{_esc(it['id'])}">{choices}</div>
              </div>""")
        overall_cur = existing.overall if existing else ""
        overall_choices = "".join(
            f'<label class="choice"><input type="radio" name="overall" value="{v}"{" checked" if overall_cur == v else ""}><span>{v}</span></label>'
            for v in ("good", "bad")
        )
        annotator = _esc(existing.annotator if existing else "")
        note = _esc(existing.note if existing else "")

        content = f"""
        <div class="content-pad">
          <div class="card-stack">
            <div class="card">
              <div class="eyebrow">USER MESSAGE</div>
              <p class="post-text msg-line">{_esc(user_message or ev.task_id)}</p>
            </div>
            <div class="card">
              <div class="card-head"><h3>Final reply</h3><span class="pill-select">output</span></div>
              <p class="post-text reply-block">{_md_inline(ev.final_reply or "(empty)")}</p>
            </div>
            <div class="run-card">
              <div class="run-head">
                <span class="run-status">trace</span>
                <span class="run-id">{_esc(ev.run_id)}</span>
                <span class="spacer"></span>
                <span class="run-id">{len(_tool_calls(ev))} tool calls · {len(_llm_calls(ev))} llm calls</span>
              </div>
              <div class="trace-list">{_trace_rows(ev)}</div>
            </div>
            <details class="code-card state-details">
              <summary class="code-head"><span>final_state.json</span><span class="pill-select">click to expand</span></summary>
              <pre>{_esc(state_pretty)}</pre>
            </details>
          </div>
        </div>"""

        panel = f"""
        <aside class="panel">
          <form method="post" action="/label/save" class="panel-form">
            <input type="hidden" name="run_id" value="{_esc(run_id)}">
            <div class="panel-head">
              <div>
                <div class="eyebrow">ANNOTATION · {pos} / {total}</div>
                <h2 class="panel-title">Label this run</h2>
              </div>
              <span class="pill-select">{'editing' if existing else 'new'}</span>
            </div>
            <div class="card panel-card">
              <div class="panel-meta-row">
                <span class="run-id">{_esc(ev.run_id)}</span>{_chip(res)}
              </div>
              <div class="panel-meta-sub mono">task {_esc(ev.task_id)} · {_esc(ev.config)} · k{ev.run_index} · {_esc(ev.meta.get("model") or ev.config)}</div>
              <div class="progress"><span style="--w:{pct:.1f}%"></span></div>
              <div class="usage-meta"><span>{labeled_n}/{total} labeled</span><span>queue progress</span></div>
            </div>
            <div class="card panel-card">
              <div class="card-head"><h3>Rubric</h3><span class="pill-select">binary judge</span></div>
              <div class="rubric-block">{''.join(item_rows)}</div>
            </div>
            <div class="card panel-card">
              <div class="card-head"><h3>Overall</h3><span class="pill-select">label</span></div>
              <div class="choice-group" role="radiogroup" aria-label="overall">{overall_choices}</div>
              <div class="field-row">
                <label class="field-label" for="annotator">annotator</label>
                <input class="text-input" id="annotator" name="annotator" value="{annotator}" placeholder="your name">
              </div>
              <div class="field-row">
                <label class="field-label" for="note">note</label>
                <input class="text-input wide" id="note" name="note" value="{note}" placeholder="optional">
              </div>
            </div>
            <div class="panel-footer">
              <button class="btn-accent" type="submit">Save &amp; next</button>
              <a class="btn-contrast" href="/label-queue">Skip</a>
            </div>
          </form>
        </aside>"""
        topbar = '<a class="btn-contrast" href="/">← Runs</a>'
        return base(
            title="Label",
            eyebrow=f"LABEL / {ev.run_id}",
            content=content,
            panel=panel,
            nav="queue",
            topbar_right=topbar,
        )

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

    # --------------------------------------------------------------- report
    @app.get("/report")
    def report_view():
        md = report_dir / "report.md"
        rep = load_formatted()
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
        if not md.exists():
            body = '<div class="empty-state">no report yet · run <code class="inline">python -m eval_lu report --gate config/gate.toml</code></div>'
        else:
            body = f'<div class="card report-card">{_md_to_html(md.read_text(encoding="utf-8"))}</div>'
        content = f'<div class="content-pad"><div class="kpi-grid">{kpis}</div><div class="card-stack report-stack">{body}</div></div>'
        return base(
            title="Report",
            eyebrow="EVAL-LU / AGGREGATED REPORT",
            content=content,
            nav="report",
            topbar_right=gate_chip or '<span class="pill-select">no weighted score</span>',
        )

    return app
