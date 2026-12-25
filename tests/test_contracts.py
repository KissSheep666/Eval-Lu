import json

from eval_lu.contracts import (
    Label,
    Result,
    Scope,
    Task,
    TraceEvent,
    Evidence,
    read_jsonl,
    write_jsonl,
)


def test_scope_and_result_values():
    assert Scope.STATE.value == "state"
    assert Scope.TRACE.value == "trace"
    assert {r.value for r in Result} == {"PASS", "FAIL", "UNKNOWN", "ERROR"}


def test_task_roundtrip_ignores_unknown_keys():
    t = Task.from_dict(
        {
            "task_id": "T-1",
            "family": "f",
            "user_message": "m",
            "expected_state": {"no_refund_change": True},
            "extra_field": 123,
        }
    )
    assert t.task_id == "T-1"
    assert t.expected_state == {"no_refund_change": True}
    assert Task.from_dict(t.to_dict()) == t


def test_evidence_save_load_roundtrip(tmp_path):
    ev = Evidence(
        run_id="r1",
        task_id="T-1",
        config="strong",
        run_index=2,
        meta={"model": "deepseek-chat"},
        trace=[TraceEvent(seq=0, t="2026-01-15T10:00:00", type="tool_call", name="get_order", args={"order_id": "O-1001"}).to_dict()],
        final_state={"orders": []},
        final_reply="好的",
    )
    path = tmp_path / "evidence.json"
    ev.save(str(path))
    loaded = Evidence.load(str(path))
    assert loaded == ev
    assert loaded.trace[0]["name"] == "get_order"


def test_jsonl_roundtrip(tmp_path):
    path = tmp_path / "labels.jsonl"
    labels = [Label(run_id="r1", overall="good", item_results={"R1": "PASS"}), Label(run_id="r2", overall="bad")]
    write_jsonl(str(path), [l.to_dict() for l in labels])
    back = [Label.from_dict(r) for r in read_jsonl(str(path))]
    assert back == labels
    assert json.loads(path.read_text(encoding="utf-8").splitlines()[0])["run_id"] == "r1"
