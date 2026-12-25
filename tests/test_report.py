import json
from pathlib import Path

from eval_lu import cli
from eval_lu.contracts import Evidence, Verdict
from eval_lu.report import build_report, evaluate_gate, load_gate

ROOT = Path(__file__).resolve().parent.parent


def _ev(run_id, task_id="T-001", config="strong", k=0):
    return Evidence(run_id=run_id, task_id=task_id, config=config, run_index=k)


def _v(run_id, result, scope="state", aid="a"):
    return Verdict(run_id=run_id, assertion_id=aid, result=result, scope=scope)


def test_stability_passk_and_flake():
    evs = [_ev("r-k0", k=0), _ev("r-k1", k=1)]
    verdicts = {"r-k0": [_v("r-k0", "PASS")], "r-k1": [_v("r-k1", "FAIL")]}
    rep = build_report(evs, verdicts)
    st = rep["stability"]
    assert st["k"] == 2 and st["groups"] == 1
    assert st["pass_all_rate"] == 0.0
    assert st["pass_any_rate"] == 1.0
    assert st["flake_rate"] == 1.0
    assert rep["runs"][0]["family"] == ""  # no family map passed
    assert rep["code"]["mandatory_fail"] == 1


def test_layers_and_assertion_failures():
    ev = _ev("r1")
    verdicts = {
        "r1": [
            _v("r1", "PASS", "state", "a1"),
            _v("r1", "FAIL", "trace", "a2"),
            _v("r1", "UNKNOWN", "output_fact", "a3"),
        ]
    }
    rep = build_report([ev], verdicts)
    assert rep["layers"]["state"]["pass"] == 1
    assert rep["layers"]["trace"]["fail"] == 1
    assert rep["layers"]["output_fact"]["unknown"] == 1
    assert rep["runs"][0]["code_result"] == "FAIL"
    assert rep["assertion_failures"] == {"a2": 1}


def test_gate_rules():
    gate = load_gate(ROOT / "config" / "gate.toml")
    rep = {
        "code": {"mandatory_fail": 2},
        "judge": {"items": {"R1": {"pass_rate": 0.5, "unknown_rate": 0.4, "total": 10}}},
        "stability": {"groups": 4, "k": 3, "pass_all_rate": 0.5, "pass_any_rate": 1.0, "flake_rate": 0.5},
    }
    res = evaluate_gate(rep, gate)
    assert res["passed"] is False
    assert len(res["reasons"]) >= 4
    ok = {
        "code": {"mandatory_fail": 0},
        "judge": {"items": {"R1": {"pass_rate": 1.0, "unknown_rate": 0.0, "total": 10}}},
        "stability": {"groups": 4, "k": 3, "pass_all_rate": 1.0, "pass_any_rate": 1.0, "flake_rate": 0.0},
    }
    assert evaluate_gate(ok, gate)["passed"] is True


def test_cli_end_to_end_rules(tmp_path):
    base = tmp_path / "base.db"
    out = tmp_path / "runs"
    rep_dir = tmp_path / "rep"
    assert cli.main(["run", "--configs", "rules", "--k", "2", "--out", str(out), "--base", str(base)]) == 0
    assert cli.main(["assert", "--runs", str(out), "--base", str(base)]) == 0
    rc = cli.main(
        [
            "report",
            "--runs", str(out),
            "--out", str(rep_dir),
            "--gate", str(ROOT / "config" / "gate.toml"),
            "--tasks", str(ROOT / "data" / "tasks.jsonl"),
        ]
    )
    assert rc == 0
    rep = json.loads((rep_dir / "report.json").read_text(encoding="utf-8"))
    assert rep["configs"]["rules"]["pass_rate"] == 1.0
    assert rep["stability"]["pass_all_rate"] == 1.0
    assert rep["gate"]["passed"] is True
    assert (rep_dir / "report.md").exists()
