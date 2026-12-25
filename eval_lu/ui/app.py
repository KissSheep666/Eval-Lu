"""Tiny local Flask UI: annotation page (primary), report page, evidence detail.

Not the contribution -- kept to a single file and plain HTML/JS on purpose.
Run: python -m eval_lu ui
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..contracts import Evidence, Label, read_jsonl


PAGE = """<!doctype html>
<html lang="zh"><head><meta charset="utf-8"><title>Eval-Lu</title>
<style>
 body{font-family:system-ui,-apple-system,"Segoe UI",sans-serif;margin:0;background:#f6f7f9;color:#1c1f23}
 header{background:#1f2937;color:#fff;padding:10px 18px;font-size:15px}
 header a{color:#9fc3ff;margin-left:14px;text-decoration:none}
 main{max-width:1080px;margin:18px auto;padding:0 16px}
 .card{background:#fff;border:1px solid #dde1e6;border-radius:8px;padding:14px 16px;margin-bottom:14px}
 table{border-collapse:collapse;width:100%;font-size:13px}
 th,td{border:1px solid #e3e6ea;padding:6px 8px;text-align:left;vertical-align:top}
 th{background:#f0f2f5}
 pre{background:#fff;border:1px solid #dde1e6;border-radius:6px;padding:10px;overflow:auto;font-size:12px;max-height:360px}
 .tr{background:#f7f7f7;border-left:3px solid #94a3b8;padding:4px 8px;margin:4px 0;font-size:12px;white-space:pre-wrap}
 .ok{color:#0f7b3f}.bad{color:#b42318}
 label{margin-right:10px}
 button{background:#2563eb;color:#fff;border:0;border-radius:6px;padding:8px 16px;cursor:pointer}
</style></head><body>
<header>Eval-Lu <a href="/">Runs</a><a href="/report">Report</a></header>
<main>%%BODY%%</main></body></html>"""


def _page(body: str) -> str:
    return PAGE.replace("%%BODY%%", body)


def _esc(text: Any) -> str:
    import html

    return html.escape(str(text))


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

    app = Flask(__name__)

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

    def find(run_id: str) -> Evidence | None:
        return next((e for e in load_evidence() if e.run_id == run_id), None)

    @app.get("/")
    def index():
        evs = load_evidence()
        labels = load_labels()
        rows = []
        for ev in evs:
            lab = labels.get(ev.run_id)
            status = "✅ " + (lab.overall or "-") if lab else "—"
            reply = (ev.final_reply or "").replace("\n", " ")[:70]
            rows.append(
                f"<tr><td><a href='/label/{ev.run_id}'>{_esc(ev.run_id)}</a></td>"
                f"<td>{_esc(ev.task_id)}</td><td>{_esc(ev.config)}</td>"
                f"<td>{_esc(reply)}</td><td>{status}</td>"
                f"<td><a href='/evidence/{ev.run_id}'>json</a></td></tr>"
            )
        body = (
            "<div class='card'><h3>Evidence runs</h3>"
            f"<p>runs dir: {_esc(runs_dir)} · {len(evs)} records</p>"
            "<table><tr><th>run</th><th>task</th><th>config</th><th>reply</th><th>label</th><th></th></tr>"
            + "".join(rows)
            + "</table></div>"
        )
        return _page(body)

    @app.get("/evidence/<run_id>")
    def evidence_view(run_id: str):
        ev = find(run_id)
        if ev is None:
            abort(404)
        pretty = json.dumps(ev.to_dict(), ensure_ascii=False, indent=2)
        return _page(f"<div class='card'><h3>{_esc(run_id)}</h3><pre>{_esc(pretty)}</pre></div>")

    @app.get("/label/<run_id>")
    def label_page(run_id: str):
        ev = find(run_id)
        if ev is None:
            abort(404)
        items = load_rubric()
        existing = load_labels().get(run_id)
        trace_html = []
        for e in ev.trace or []:
            t = e.get("type")
            if t == "tool_call":
                trace_html.append(f"<div class='tr'>#{e.get('seq')} CALL {_esc(e.get('name'))} {_esc(json.dumps(e.get('args'), ensure_ascii=False))}</div>")
            elif t == "tool_result":
                trace_html.append(f"<div class='tr'>#{e.get('seq')} RESULT {_esc(e.get('name'))} {_esc(json.dumps(e.get('result'), ensure_ascii=False))[:400]}</div>")
            elif t == "final":
                trace_html.append(f"<div class='tr'>#{e.get('seq')} FINAL {_esc(e.get('content'))}</div>")
        item_rows = []
        for it in items:
            cur = existing.item_results.get(it["id"]) if existing else ""
            opts = "".join(
                f"<label><input type='radio' name='item__{it['id']}' value='{v}' {'checked' if cur == v else ''}>{v}</label>"
                for v in ("PASS", "FAIL", "UNKNOWN")
            )
            item_rows.append(f"<tr><td>{_esc(it['id'])}</td><td>{_esc(it['text'])}</td><td>{opts}</td></tr>")
        state_pretty = json.dumps(ev.final_state, ensure_ascii=False, indent=2)
        body = f"""
        <div class='card'><h3>{_esc(ev.run_id)}</h3>
          <p><b>trace</b></p>{''.join(trace_html)}
          <p><b>final reply</b></p><pre>{_esc(ev.final_reply)}</pre>
          <p><b>final state</b></p><pre>{_esc(state_pretty)}</pre>
        </div>
        <form method='post' action='/label/save' class='card'>
          <input type='hidden' name='run_id' value='{_esc(run_id)}'>
          <h3>Human label</h3>
          <table><tr><th>item</th><th>rubric text</th><th>label</th></tr>{''.join(item_rows)}</table>
          <p>overall: <label><input type='radio' name='overall' value='good'>good</label>
             <label><input type='radio' name='overall' value='bad'>bad</label></p>
          <p>annotator: <input name='annotator' value=''> note: <input name='note' style='width:50%'></p>
          <button type='submit'>Save label</button>
        </form>"""
        return _page(body)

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
        # replace existing label for the same run, else append
        existing = [l for l in (Label.from_dict(r) for r in read_jsonl(str(labels_path))) if l.run_id != run_id] if labels_path.exists() else []
        existing.append(label)
        with open(labels_path, "w", encoding="utf-8") as fh:
            for l in existing:
                fh.write(json.dumps(l.to_dict(), ensure_ascii=False) + "\n")
        return redirect(url_for("index"))

    @app.get("/report")
    def report_view():
        md = report_dir / "report.md"
        if not md.exists():
            return _page("<div class='card'><h3>Report</h3><p>no report yet: run <code>python -m eval_lu report</code></p></div>")
        return _page(f"<div class='card'><h3>Report</h3><pre>{_esc(md.read_text(encoding='utf-8'))}</pre></div>")

    return app
