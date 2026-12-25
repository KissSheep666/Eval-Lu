"""Local Flask UI: runs feed, annotation page, evidence detail, report page.

Visual language follows the opencode-x-ui kit (tokens.css + components.css):
dark-first, pure-black canvas, glass topbar, 16px cards, pill controls.
Not the thesis contribution -- one Python file plus static assets.
"""
from __future__ import annotations

import html
import json
import re
from pathlib import Path
from typing import Any

from ..contracts import Evidence, Label, read_jsonl, Verdict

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
<div class="app">
  <aside class="sidebar">
    <a class="brand" href="/">
      <span class="brand-mark">EL</span><span class="brand-name">Eval-Lu</span><span class="brand-badge">0.1</span>
    </a>
    <div class="workspace-card">
      <span class="workspace-avatar">商</span>
      <div class="workspace-meta"><strong>电商售后域</strong><span class="mono">base · 6 tools</span></div>
      <svg class="icon chev" viewBox="0 0 24 24" aria-hidden="true"><path d="M8 10l4 4 4-4"/></svg>
    </div>
    <nav class="side-nav">
      <div class="nav-label">Workspace</div>
      <a class="nav-item {nav_runs}" href="/">{icon_runs}<span>Runs</span><span class="nav-count">{n_runs}</span></a>
      <a class="nav-item {nav_report}" href="/report">{icon_report}<span>Report</span></a>
      <a class="nav-item" href="/label-queue">{icon_tag}<span>Label queue</span></a>
    </nav>
    <div class="side-bottom">
      <div class="user-card">
        <span class="avatar avatar-sm avatar-l">A</span>
        <div class="user-meta"><strong>annotator</strong><span>{n_labeled} labeled / {n_runs}</span></div>
        <button class="icon-btn theme-btn" id="themeBtn" type="button" aria-label="切换主题">{icon_moon}{icon_sun}</button>
      </div>
    </div>
  </aside>
  <main class="main">
    <header class="topbar">
      <div class="mobile-brand"><span class="brand-mark">EL</span><span class="brand-name">Eval-Lu</span></div>
      <div class="page-title"><div class="eyebrow">{eyebrow}</div><h1>{title}</h1></div>
      <div class="topbar-right">{topbar_right}</div>
    </header>
    {content}
  </main>
  <aside class="rail">
    <div class="rail-inner">{rail}</div>
  </aside>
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


def _tool_calls(ev: Evidence) -> list[dict[str, Any]]:
    return [e for e in (ev.trace or []) if e.get("type") == "tool_call"]


def _llm_calls(ev: Evidence) -> list[dict[str, Any]]:
    return [e for e in (ev.trace or []) if e.get("type") == "llm_call"]


def _short(value: Any, limit: int = 140) -> str:
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, default=str)
    return text if len(text) <= limit else text[:limit] + "…"


def create_app(
    runs_dir: Path | None = None,
    labels_path: Path | None = None,
    rubric_path: Path | None = None,
    report_dir: Path | None = None,
):
    from flask import Flask, abort, redirect, render_template_string, request, url_for

    root = Path(__file__).resolve().parents[2]
    runs_dir = Path(runs_dir or root / "runs" / "default")
    labels_path = Path(labels_path or root / "data" / "labels.jsonl")
    rubric_path = Path(rubric_path or root / "data" / "rubric.json")
    report_dir = Path(report_dir or root / "reports" / "latest")

    app = Flask(__name__, static_folder=str(STATIC_DIR), static_url_path="/static")

    def load_task_messages() -> dict[str, str]:
        p = root / "data" / "tasks.jsonl"
        if not p.exists():
            return {}
        return {r["task_id"]: r.get("user_message", "") for r in read_jsonl(str(p))}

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

    def rail_overview(evs: list[Evidence], results: dict[str, str], labels: dict[str, Label]) -> str:
        n = len(evs)
        counts = {"PASS": 0, "FAIL": 0, "INCONCLUSIVE": 0, "NONE": 0}
        for e in evs:
            counts[results.get(e.run_id, "NONE")] += 1
        passed = counts["PASS"]
        rate = (passed / n * 100.0) if n else 0.0
        labeled = sum(1 for e in evs if e.run_id in labels)
        bar = max(0.0, min(100.0, rate))
        card = f"""
        <div class="card">
          <div class="card-head"><h3>Run overview</h3><span class="pill-select">{n} runs</span></div>
          <div class="usage-big"><strong>{rate:.1f}%</strong><span>deterministic pass rate</span></div>
          <div class="progress"><span style="--w:{bar:.1f}%"></span></div>
          <div class="usage-meta"><span>{passed} pass</span><span>{counts['FAIL']} fail</span><span>{counts['INCONCLUSIVE']} inconclusive</span></div>
          <div class="usage-grid">
            <div><span>pass</span><strong>{counts['PASS']}</strong></div>
            <div><span>fail</span><strong>{counts['FAIL']}</strong></div>
            <div><span>labeled</span><strong>{labeled}/{n}</strong></div>
          </div>
        </div>"""
        legend = """
        <div class="card">
          <div class="card-head"><h3>Verdict legend</h3></div>
          <div class="legend-list">
            <div class="legend-row"><span class="chip pass">PASS</span><span class="legend-text">所有 mandatory 断言通过</span></div>
            <div class="legend-row"><span class="chip fail">FAIL</span><span class="legend-text">任一 mandatory 断言失败</span></div>
            <div class="legend-row"><span class="chip unknown">UNKNOWN</span><span class="legend-text">证据不足 / 判官分歧</span></div>
          </div>
        </div>"""
        items = load_rubric()
        rubric_rows = "".join(
            f'<div class="trend-item"><span class="trend-idx">{_esc(i + 1)}</span>'
            f'<div class="trend-body"><span class="trend-name mono">{_esc(it["id"])}</span>'
            f'<span class="trend-meta">{_esc(it["text"])}</span></div></div>'
            for i, it in enumerate(items)
        )
        rubric_card = f"""
        <div class="card">
          <div class="card-head"><h3>Rubric items</h3><span class="pill-select">binary judge</span></div>
          <div class="trends-list">{rubric_rows}</div>
        </div>"""
        source = f'<div class="rail-footer">runs dir · <span class="mono">{_esc(runs_dir)}</span><br>eval-lu 0.1 · opencode-x-ui kit</div>'
        return card + legend + rubric_card + source

    def base(
        *,
        title: str,
        eyebrow: str,
        content: str,
        rail: str = "",
        nav: str = "runs",
        topbar_right: str = "",
    ) -> str:
        evs = load_evidence()
        labels = load_labels()
        return BASE.format(
            title=_esc(title),
            eyebrow=_esc(eyebrow),
            content=content,
            rail=rail or rail_overview(evs, load_results(), labels),
            nav_runs="active" if nav == "runs" else "",
            nav_report="active" if nav == "report" else "",
            n_runs=len(evs),
            n_labeled=len(labels),
            topbar_right=topbar_right,
            icon_runs=ICON_RUNS,
            icon_report=ICON_REPORT,
            icon_tag=ICON_TAG,
            icon_moon=ICON_MOON,
            icon_sun=ICON_SUN,
        )

    # ------------------------------------------------------------------ runs
    @app.get("/")
    def index():
        evs = load_evidence()
        labels = load_labels()
        results = load_results()
        posts: list[str] = []
        for ev in evs:
            av_cls, av_text = _avatar(ev.config)
            res = results.get(ev.run_id)
            lab = labels.get(ev.run_id)
            lab_chip = f'<span class="chip draft">labeled: {_esc(lab.overall or "?")}</span>' if lab else '<span class="chip">unlabeled</span>'
            calls = _tool_calls(ev)
            lcalls = _llm_calls(ev)
            log_line = "no tool calls"
            if calls:
                last = calls[-1]
                log_line = f"#{last.get('seq')} {last.get('name')}({_short(last.get('args'), 90)})"
            elif ev.final_reply:
                log_line = _short(ev.final_reply, 110)
            reply = _short(ev.final_reply, 320)
            model = ev.meta.get("model") or ev.config
            search_blob = f"{ev.run_id} {ev.task_id} {ev.config} {ev.final_reply}".lower()
            res_attr = res or "none"
            labeled_attr = "1" if lab else "0"
            posts.append(f"""
            <article class="post run-post" data-result="{res_attr}" data-labeled="{labeled_attr}" data-search="{_esc(search_blob)}">
              <div class="avatar {av_cls}">{_esc(av_text)}</div>
              <div class="post-main">
                <div class="post-head">
                  <a class="post-name mono" href="/label/{_esc(ev.run_id)}">{_esc(ev.run_id)}</a>
                  <span class="post-handle">task {_esc(ev.task_id)} · config {_esc(ev.config)}</span>
                  <span class="post-time">k{ev.run_index}</span>
                  <span class="post-chips">{_chip(res)}{lab_chip}</span>
                </div>
                <div class="post-text">{_md_inline(reply)}</div>
                <div class="run-card">
                  <div class="run-head">
                    <span class="run-status">{_esc(ev.config)}</span>
                    <span class="run-id">{_esc(ev.run_id)}</span>
                    <span class="spacer"></span>
                    <span class="run-id">{_esc(model)}</span>
                  </div>
                  <div class="run-stats">
                    <div class="run-stat"><span>tool calls</span><strong>{len(calls)}</strong></div>
                    <div class="run-stat"><span>llm calls</span><strong>{len(lcalls)}</strong></div>
                    <div class="run-stat"><span>events</span><strong>{len(ev.trace or [])}</strong></div>
                  </div>
                  <div class="run-log">{_esc(log_line)}</div>
                </div>
                <div class="post-actions">
                  <a class="btn-contrast" href="/label/{_esc(ev.run_id)}">Label</a>
                  <a class="btn-contrast" href="/evidence/{_esc(ev.run_id)}">Evidence JSON</a>
                </div>
              </div>
            </article>""")
        content = f"""
        <div class="feed">
          <div class="feed-tools">
            <div class="search-box">
              <svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="M20 20l-3.5-3.5"/></svg>
              <input id="search" type="search" placeholder="Search runs, tasks, replies (⌘K)" aria-label="Search runs">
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
          <div class="feed-list" id="feedList">
            {''.join(posts) or '<div class="empty-state">no evidence yet · run <code class="inline">python -m eval_lu run --configs rules</code></div>'}
          </div>
        </div>"""
        return base(
            title="Runs",
            eyebrow="EVAL-LU / EVIDENCE FEED",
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
        <div class="card-stack">
          <div class="card">
            <div class="card-head"><h3>{_esc(ev.run_id)}</h3><span class="post-chips">{_chip(res)}
              <a class="btn-contrast" href="/label/{_esc(ev.run_id)}">Label this run</a>
              <a class="btn-contrast" href="/">Back</a></span></div>
            <p class="eyebrow" style="margin-top:8px">EVIDENCE PACKAGE · trace + final state + reply + meta</p>
          </div>
          <div class="code-card">
            <div class="code-head"><span>evidence.json</span><span class="pill-select">read-only</span></div>
            <pre>{_esc(pretty)}</pre>
          </div>
        </div>"""
        return base(title="Evidence", eyebrow=f"EVIDENCE / {ev.run_id}", content=content, nav="runs")

    # ---------------------------------------------------------------- label
    @app.get("/label-queue")
    def label_queue():
        labels = load_labels()
        for ev in load_evidence():
            if ev.run_id not in labels:
                return redirect(url_for("label_page", run_id=ev.run_id))
        return redirect(url_for("index"))

    @app.get("/label/<run_id>")
    def label_page(run_id: str):
        ev = find(run_id)
        if ev is None:
            abort(404)
        items = load_rubric()
        existing = load_labels().get(run_id)
        res = load_results().get(ev.run_id)
        user_message = load_task_messages().get(ev.task_id, "")

        rows: list[str] = []
        for e in ev.trace or []:
            kind = e.get("type")
            seq = _esc(e.get("seq"))
            if kind == "tool_call":
                rows.append(
                    f'<div class="trace-row"><span class="trace-kind call">CALL</span><span class="trace-name">#{seq} {_esc(e.get("name"))}</span>'
                    f'<span class="trace-args">{_esc(_short(e.get("args"), 180))}</span></div>'
                )
            elif kind == "tool_result":
                rows.append(
                    f'<div class="trace-row"><span class="trace-kind result">RES</span><span class="trace-name">#{seq} {_esc(e.get("name"))}</span>'
                    f'<span class="trace-args">{_esc(_short(e.get("result"), 180))}</span></div>'
                )
            elif kind == "llm_call":
                rows.append(
                    f'<div class="trace-row"><span class="trace-kind llm">LLM</span><span class="trace-name">#{seq} {_esc(e.get("name"))}</span>'
                    f'<span class="trace-args">{_esc(e.get("latency_ms") or "cached")}{" ms" if e.get("latency_ms") else ""}</span></div>'
                )
            elif kind == "final":
                rows.append(
                    f'<div class="trace-row"><span class="trace-kind final">FINAL</span><span class="trace-name">#{seq}</span>'
                    f'<span class="trace-args">{_esc(_short(e.get("content"), 180))}</span></div>'
                )
        calls = _tool_calls(ev)
        llm_n = len(_llm_calls(ev))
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
        <div class="card-stack">
          <div class="card">
            <div class="post-head">
              <span class="avatar avatar-sm avatar-bot" aria-hidden="true">{_esc(ev.config[0].upper())}</span>
              <span class="post-name mono">{_esc(ev.run_id)}</span>
              <span class="post-handle">task {_esc(ev.task_id)} · config {_esc(ev.config)}</span>
              <span class="post-chips">{_chip(res)}</span>
            </div>
            <p class="field-label">user_message</p>
            <p class="post-text">{_esc(user_message or ev.task_id)}</p>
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
              <span class="run-id">{len(calls)} tool calls · {llm_n} llm calls</span>
            </div>
            <div class="trace-list">{''.join(rows) or '<div class="trace-row"><span class="trace-args">no events</span></div>'}</div>
          </div>

          <div class="code-card">
            <div class="code-head"><span>final_state.json</span><span class="pill-select">sqlite snapshot</span></div>
            <pre>{_esc(state_pretty)}</pre>
          </div>

          <form method="post" action="/label/save" class="card label-form">
            <input type="hidden" name="run_id" value="{_esc(run_id)}">
            <div class="card-head">
              <h3>Human label</h3>
              <span class="pill-select">{'editing existing' if existing else 'new'}</span>
            </div>
            <div class="rubric-block">{''.join(item_rows)}</div>
            <div class="field-row">
              <span class="field-label">overall</span>
              <div class="choice-group" role="radiogroup" aria-label="overall">{overall_choices}</div>
            </div>
            <div class="field-row">
              <label class="field-label" for="annotator">annotator</label>
              <input class="text-input" id="annotator" name="annotator" value="{annotator}" placeholder="your name">
              <label class="field-label" for="note">note</label>
              <input class="text-input wide" id="note" name="note" value="{note}" placeholder="optional">
            </div>
            <div class="form-actions">
              <button class="btn-accent" type="submit">Save label</button>
              <a class="btn-contrast" href="/">Cancel</a>
            </div>
          </form>
        </div>"""
        topbar = f'<a class="btn-contrast" href="/">← Runs</a>'
        return base(title="Label", eyebrow=f"LABEL / {ev.run_id}", content=content, nav="runs", topbar_right=topbar)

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
        return redirect(url_for("index") + "?saved=1")

    # --------------------------------------------------------------- report
    @app.get("/report")
    def report_view():
        md = report_dir / "report.md"
        if not md.exists():
            body = '<div class="empty-state">no report yet · run <code class="inline">python -m eval_lu report --gate config/gate.toml</code></div>'
        else:
            body = f'<div class="card report-card">{_md_to_html(md.read_text(encoding="utf-8"))}</div>'
        content = f'<div class="card-stack">{body}</div>'
        return base(
            title="Report",
            eyebrow="EVAL-LU / AGGREGATED REPORT",
            content=content,
            nav="report",
            topbar_right='<span class="pill-select">no weighted score</span>',
        )

    return app
