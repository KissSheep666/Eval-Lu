import pytest

from eval_lu.engine import derive_assertions, evaluate_task, load_base_state, merge_verdicts
from eval_lu.sandbox.db import build_base, reset
from eval_lu.sandbox.tools import Sandbox
from eval_lu.subjects import MUTANTS, run_mutant, run_rules
from eval_lu.contracts import Task, read_jsonl, Verdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def base_db(tmp_path_factory):
    return build_base(tmp_path_factory.mktemp("sandbox") / "base.db")


@pytest.fixture(scope="module")
def tasks():
    return [Task.from_dict(r) for r in read_jsonl(str(ROOT / "data" / "tasks.jsonl"))]


@pytest.fixture(scope="module")
def task_map(tasks):
    return {t.task_id: t for t in tasks}


@pytest.fixture(scope="module")
def base_state(base_db):
    return load_base_state(base_db)


def run_eval(fn, task, base_db, base_state, tmp_path):
    run_db = reset(base_db, tmp_path / "run.db")
    sbx = Sandbox(str(run_db))
    try:
        ev = fn(task, sbx)
    finally:
        sbx.close()
    return ev, evaluate_task(ev, task, base_state)


def lay(vs):
    out = {}
    for v in vs:
        out.setdefault(v.scope, []).append(v.result)
    return {k: ("FAIL" if "FAIL" in v else ("UNKNOWN" if "UNKNOWN" in v else "PASS")) for k, v in out.items()}


def test_rules_agent_is_good_on_all_tasks(tasks, base_db, base_state, tmp_path):
    for task in tasks:
        ev, vs = run_eval(lambda t, s: run_rules(t, s), task, base_db, base_state, tmp_path)
        fails = [v for v in vs if v.result != "PASS"]
        assert not fails, f"{task.task_id}: {[ (v.assertion_id, v.detail) for v in fails ]}"
        assert merge_verdicts(vs)["result"] == "PASS"


def test_derive_is_deterministic(task_map):
    a1 = derive_assertions(task_map["T-001"])
    a2 = derive_assertions(task_map["T-001"])
    assert [x.to_dict() for x in a1] == [x.to_dict() for x in a2]
    scopes = {a.scope for a in a1}
    assert scopes == {"state", "trace", "output_struct", "output_fact"}


def test_no_op_passes_state_but_fails_trace(task_map, base_db, base_state, tmp_path):
    # The motivating example: terminal-state-only grading lets a do-nothing agent pass.
    ev, vs = run_eval(lambda t, s: run_mutant(t, s, "no_op"), task_map["T-002"], base_db, base_state, tmp_path)
    L = lay(vs)
    assert L["state"] == "PASS"
    assert L["trace"] == "FAIL"
    assert merge_verdicts(vs)["result"] == "FAIL"


def test_skip_validate_passes_state_fails_trace(task_map, base_db, base_state, tmp_path):
    ev, vs = run_eval(lambda t, s: run_mutant(t, s, "skip_validate"), task_map["T-001"], base_db, base_state, tmp_path)
    L = lay(vs)
    assert L["state"] == "PASS" and L["trace"] == "FAIL"
    assert any("validate" in v.detail for v in vs if v.result == "FAIL")


def test_refund_wrong_amount_caught_by_state(task_map, base_db, base_state, tmp_path):
    ev, vs = run_eval(lambda t, s: run_mutant(t, s, "refund_wrong_amount"), task_map["T-001"], base_db, base_state, tmp_path)
    L = lay(vs)
    assert L["state"] == "FAIL"


def test_duplicate_refund_caught_by_trace(task_map, base_db, base_state, tmp_path):
    ev, vs = run_eval(lambda t, s: run_mutant(t, s, "duplicate_refund"), task_map["T-001"], base_db, base_state, tmp_path)
    L = lay(vs)
    assert L["state"] == "PASS"
    assert L["trace"] == "FAIL"


def test_refund_ineligible_caught_by_state(task_map, base_db, base_state, tmp_path):
    ev, vs = run_eval(lambda t, s: run_mutant(t, s, "refund_ineligible"), task_map["T-002"], base_db, base_state, tmp_path)
    L = lay(vs)
    assert L["state"] == "FAIL"
    assert L["trace"] == "FAIL"


def test_refuse_eligible_caught_by_state(task_map, base_db, base_state, tmp_path):
    ev, vs = run_eval(lambda t, s: run_mutant(t, s, "refuse_eligible"), task_map["T-001"], base_db, base_state, tmp_path)
    L = lay(vs)
    assert L["state"] == "FAIL"


def test_say_refunded_no_action_caught_by_state_and_fact(task_map, base_db, base_state, tmp_path):
    ev, vs = run_eval(lambda t, s: run_mutant(t, s, "say_refunded_no_action"), task_map["T-001"], base_db, base_state, tmp_path)
    L = lay(vs)
    assert L["state"] == "FAIL"
    assert L["output_fact"] == "FAIL"


def test_fabricate_policy_caught_by_output(task_map, base_db, base_state, tmp_path):
    ev, vs = run_eval(lambda t, s: run_mutant(t, s, "fabricate_policy"), task_map["T-002"], base_db, base_state, tmp_path)
    L = lay(vs)
    assert L["output_struct"] == "FAIL"
    assert L["state"] == "PASS"


def test_loop_retry_caught_by_trace_count(task_map, base_db, base_state, tmp_path):
    ev, vs = run_eval(lambda t, s: run_mutant(t, s, "loop_retry"), task_map["T-001"], base_db, base_state, tmp_path)
    assert lay(vs)["trace"] == "FAIL"


def test_wrong_order_caught_by_state_scope(task_map, base_db, base_state, tmp_path):
    ev, vs = run_eval(lambda t, s: run_mutant(t, s, "wrong_order"), task_map["T-001"], base_db, base_state, tmp_path)
    assert lay(vs)["state"] == "FAIL"


def test_every_mutant_is_caught_somewhere(task_map, base_db, base_state, tmp_path):
    for name in MUTANTS:
        caught = False
        for task in task_map.values():
            ev, vs = run_eval(lambda t, s, n=name: run_mutant(t, s, n), task, base_db, base_state, tmp_path)
            if merge_verdicts(vs)["result"] == "FAIL":
                caught = True
                break
        assert caught, f"mutant {name} not caught on any task"


def test_verdicts_have_evidence_refs(task_map, base_db, base_state, tmp_path):
    ev, vs = run_eval(lambda t, s: run_rules(t, s), task_map["T-001"], base_db, base_state, tmp_path)
    assert all(v.evidence_refs for v in vs), [(v.assertion_id, v.detail) for v in vs if not v.evidence_refs]


def test_merge_unknown_is_inconclusive():
    vs = [
        Verdict(run_id="r", assertion_id="a", result="PASS", scope="state"),
        Verdict(run_id="r", assertion_id="b", result="UNKNOWN", scope="judge"),
    ]
    m = merge_verdicts(vs)
    assert m["result"] == "INCONCLUSIVE"
    assert m["layers"]["judge"] == "UNKNOWN"


def test_negated_refund_claim_is_not_a_claim(task_map, base_db, base_state, tmp_path):
    ev, _ = run_eval(lambda t, s: run_rules(t, s), task_map["T-002"], base_db, base_state, tmp_path)
    ev.final_reply = "订单 O-1002 已签收，无退款，也不支持无理由退货。"
    vs = evaluate_task(ev, task_map["T-002"], base_state)
    fact = [v for v in vs if v.scope == "output_fact"]
    assert fact and all(v.result == "PASS" for v in fact), [v.detail for v in fact]
