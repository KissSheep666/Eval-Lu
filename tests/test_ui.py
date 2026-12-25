import json
from pathlib import Path

import pytest

from eval_lu.contracts import Task, read_jsonl
from eval_lu.sandbox.db import build_base, reset
from eval_lu.sandbox.tools import Sandbox
from eval_lu.subjects import run_rules
from eval_lu.ui.app import create_app

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture()
def ui_env(tmp_path):
    task = Task.from_dict(read_jsonl(str(ROOT / "data" / "tasks.jsonl")).__next__())
    base = build_base(tmp_path / "base.db")
    sbx = Sandbox(str(reset(base, tmp_path / "run.db")))
    try:
        ev = run_rules(task, sbx)
    finally:
        sbx.close()
    runs = tmp_path / "runs"
    runs.mkdir()
    (runs / "evidence.jsonl").write_text(
        json.dumps(ev.to_dict(), ensure_ascii=False) + "\n", encoding="utf-8"
    )
    (runs / "verdicts.jsonl").write_text(
        json.dumps(
            {
                "run_id": ev.run_id,
                "assertion_id": f"{ev.task_id}:trace:00",
                "result": "FAIL",
                "scope": "trace",
                "evidence_refs": ["trace:seq=0"],
                "detail": "no call to validate_refund",
            },
            ensure_ascii=False,
        )
        + chr(10),
        encoding="utf-8",
    )
    rep_dir = tmp_path / "report"
    rep_dir.mkdir(exist_ok=True)
    (rep_dir / "report.json").write_text(
        json.dumps(
            {
                "code": {"mandatory_fail": 1},
                "stability": {"groups": 1, "k": 1, "pass_all_rate": 0.0, "pass_any_rate": 1.0, "flake_rate": 0.0},
                "judge": None,
            }
        ),
        encoding="utf-8",
    )
    rubric = tmp_path / "rubric.json"
    rubric.write_text((ROOT / "data" / "rubric.json").read_text(encoding="utf-8"), encoding="utf-8")
    labels = tmp_path / "labels.jsonl"
    app = create_app(
        runs_dir=runs, labels_path=labels, rubric_path=rubric, report_dir=tmp_path / "report"
    )
    return app.test_client(), tmp_path, ev.run_id, task


def test_chat_main_shows_conversation_trace_and_verdict(ui_env):
    client, tmp_path, run_id, task = ui_env
    r = client.get("/")
    assert r.status_code == 200
    body = r.data.decode("utf-8")
    assert "chat-layout" in body
    assert "conv-item" in body
    assert "tool-step" in body
    assert "Trace archive" in body
    assert "bubble user" in body and "bubble bot" in body
    assert "Human label" in body
    # user message comes from data/tasks.jsonl
    assert task.user_message[:8] in body


def test_archive_report_and_evidence(ui_env):
    client, tmp_path, run_id, _ = ui_env
    arch = client.get("/archive")
    assert arch.status_code == 200 and "data-table" in arch.data.decode("utf-8")
    rep = client.get("/report")
    assert rep.status_code == 200 and "Report" in rep.data.decode("utf-8")
    ev = client.get(f"/evidence/{run_id}")
    assert ev.status_code == 200 and "evidence.json" in ev.data.decode("utf-8")


def test_label_save_and_queue_redirect(ui_env):
    client, tmp_path, run_id, _ = ui_env
    assert client.get(f"/label/{run_id}").status_code == 302
    posted = client.post(
        "/label/save",
        data={
            "run_id": run_id,
            "overall": "good",
            "item__R1_conclusion_clear": "PASS",
            "annotator": "tester",
        },
    )
    assert posted.status_code == 302
    labels = [json.loads(l) for l in (tmp_path / "labels.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    assert labels[0]["run_id"] == run_id and labels[0]["item_results"]["R1_conclusion_clear"] == "PASS"
    # only run is now labeled -> queue falls back to chat index
    q = client.get("/label-queue")
    assert q.status_code == 302 and q.headers["Location"].startswith("/?") or q.headers["Location"] == "/"


def test_judge_rules_can_be_edited_added_and_deleted(ui_env):
    client, tmp_path, run_id, _ = ui_env
    page = client.get("/judge")
    assert page.status_code == 200 and "Add rubric item" in page.data.decode("utf-8")
    rubric = tmp_path / "rubric.json"
    r = client.post("/judge/save", data={"id": "R1_conclusion_clear", "text": "EDITED", "bucket": "contested"})
    assert r.status_code == 302
    data = json.loads(rubric.read_text(encoding="utf-8"))
    item = next(i for i in data["items"] if i["id"] == "R1_conclusion_clear")
    assert item["text"] == "EDITED" and item["bucket"] == "contested"
    client.post("/judge/add", data={"id": "R6_new", "text": "new item", "bucket": "contested"})
    assert any(i["id"] == "R6_new" for i in json.loads(rubric.read_text(encoding="utf-8"))["items"])
    client.post("/judge/delete", data={"id": "R6_new", "delete": "1"})
    assert not any(i["id"] == "R6_new" for i in json.loads(rubric.read_text(encoding="utf-8"))["items"])
    client.post("/judge/config", data={"model": "deepseek-chat", "temperature": "0.2"})
    assert json.loads(rubric.read_text(encoding="utf-8"))["judge"]["temperature"] == 0.2


def test_calibration_shows_judge_human_metrics(ui_env):
    client, tmp_path, run_id, _ = ui_env
    # fake judge verdicts: PASS for all rubric items
    runs = tmp_path / "runs"
    rubric = json.loads((tmp_path / "rubric.json").read_text(encoding="utf-8"))
    with open(runs / "judge.jsonl", "w", encoding="utf-8") as fh:
        for it in rubric["items"]:
            fh.write(
                json.dumps(
                    {
                        "run_id": run_id,
                        "assertion_id": f"J:{it['id']}",
                        "result": "PASS",
                        "scope": "judge",
                    },
                    ensure_ascii=False,
                )
                + "\n"
            )
    client.post(
        "/label/save",
        data={
            "run_id": run_id,
            "overall": "good",
            "item__R1_conclusion_clear": "PASS",
            "item__R2_respond_all": "FAIL",
            "annotator": "tester",
        },
    )
    cal = client.get("/calibration")
    assert cal.status_code == 200
    body = cal.data.decode("utf-8")
    assert "Disagreements" in body
    assert "R2_respond_all" in body
    assert "100.0%" in body  # R1 agreement


def test_language_toggle_assets_are_present(ui_env):
    client, tmp_path, run_id, _ = ui_env
    body = client.get("/").data.decode("utf-8")
    assert 'id="langBtn"' in body
    assert "/static/i18n.js" in body
    js = client.get("/static/i18n.js")
    assert js.status_code == 200
    text = js.data.decode("utf-8")
    assert "Save & next" in text and "保存并下一个" in text
    assert "Edit the rules" not in text  # dictionary only, no logic drift


def test_chat_has_deterministic_checks_and_blind_judge_toggle(ui_env):
    client, tmp_path, run_id, _ = ui_env
    body = client.get("/").data.decode("utf-8")
    assert 'id="revealJudgeBtn"' in body and 'aria-pressed="false"' in body
    assert "Deterministic checks" in body
    assert 'data-jump-seq="0"' in body
    assert 'data-seq="0"' in body


def test_report_has_gate_checklist_and_failure_modes(ui_env):
    client, tmp_path, run_id, _ = ui_env
    body = client.get("/report").data.decode("utf-8")
    assert "Gate checks" in body and "gate-row fail" in body
    assert "Failure modes" in body and "cluster-row" in body
