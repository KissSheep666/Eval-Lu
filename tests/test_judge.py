import json

import pytest

from eval_lu.contracts import Task, read_jsonl
from eval_lu.judge import load_rubric, parse_judge_output, run_judge_for_evidence
from eval_lu.sandbox.db import build_base, reset
from eval_lu.sandbox.tools import Sandbox
from eval_lu.subjects import run_rules
from eval_lu.subjects.llm import ChatResponse, ToolCall
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class FakeLLM:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = 0

    def chat(self, messages, tools=None, model=None, temperature=0.0):
        self.calls += 1
        reply = self.replies[min(self.calls - 1, len(self.replies) - 1)]
        if isinstance(reply, Exception):
            raise reply
        return ChatResponse(content=reply)


def _evidence(tmp_path):
    task = Task.from_dict(read_jsonl(str(ROOT / "data" / "tasks.jsonl")).__next__())
    base = build_base(tmp_path / "base.db")
    sbx = Sandbox(str(reset(base, tmp_path / "run.db")))
    try:
        return task, run_rules(task, sbx)
    finally:
        sbx.close()


def _json(item, result, reason="ok"):
    return json.dumps({"item": item, "result": result, "reason": reason, "evidence_ref": ["output:reply"]}, ensure_ascii=False)


def test_parse_judge_output_fences_and_validation():
    p = parse_judge_output('```json\n{"item": "R1", "result": "pass", "reason": "r", "evidence_ref": "e"}\n```')
    assert p["result"] == "PASS"
    assert p["evidence_refs"] == ["e"]
    with pytest.raises(ValueError):
        parse_judge_output("not json at all")
    with pytest.raises(ValueError):
        parse_judge_output('{"item":"R1","result":"MAYBE","reason":"r","evidence_ref":[]}')


def test_judge_majority_and_repeats(tmp_path):
    task, ev = _evidence(tmp_path)
    rubric = {"items": [{"id": "R1_conclusion_clear", "text": "x"}], "judge": {"model": "fake", "temperature": 0}}
    llm = FakeLLM([_json("R1_conclusion_clear", "PASS"), _json("R1_conclusion_clear", "PASS"), _json("R1_conclusion_clear", "FAIL")])
    verdicts, votes = run_judge_for_evidence(ev, rubric, llm, repeats=3, user_message=task.user_message)
    assert verdicts[0].result == "PASS"
    assert verdicts[0].scope == "judge"
    assert votes["R1_conclusion_clear"] == ["PASS", "PASS", "FAIL"]
    assert llm.calls == 3


def test_judge_tie_is_unknown(tmp_path):
    task, ev = _evidence(tmp_path)
    rubric = {"items": [{"id": "R1", "text": "x"}], "judge": {"model": "fake"}}
    llm = FakeLLM([_json("R1", "PASS"), _json("R1", "FAIL")])
    verdicts, _ = run_judge_for_evidence(ev, rubric, llm, repeats=2)
    assert verdicts[0].result == "UNKNOWN"


def test_judge_bad_output_is_error(tmp_path):
    task, ev = _evidence(tmp_path)
    rubric = {"items": [{"id": "R1", "text": "x"}], "judge": {"model": "fake"}}
    llm = FakeLLM(["garbage", "garbage"])
    verdicts, votes = run_judge_for_evidence(ev, rubric, llm, repeats=2)
    assert verdicts[0].result == "ERROR"
    assert votes["R1"] == ["ERROR", "ERROR"]


def test_rubric_items_exclude_hard_rules():
    rubric = load_rubric()
    assert len(rubric["items"]) >= 4
    assert all(i["bucket"] != "hard_rule" for i in rubric["items"])
