from eval_lu.calibrate import binary_counts, bootstrap_ci, cohen_kappa, judge_human_report


def test_kappa_perfect_and_above_chance():
    assert cohen_kappa(["PASS", "FAIL", "PASS", "FAIL"], ["PASS", "FAIL", "PASS", "FAIL"]) == 1.0
    k = cohen_kappa(["PASS", "PASS", "FAIL", "FAIL"], ["PASS", "FAIL", "PASS", "FAIL"])
    assert k is not None and abs(k) < 1e-9
    assert cohen_kappa([], []) is None


def test_binary_counts_tpr_tnr():
    # human PASS, human PASS, human FAIL, human FAIL
    # judge  PASS,       FAIL,       PASS,       FAIL
    c = binary_counts(["PASS", "FAIL", "PASS", "FAIL"], ["PASS", "PASS", "FAIL", "FAIL"])
    assert c["tp"] == 1 and c["false_fail"] == 1 and c["missed_fail"] == 1 and c["tn"] == 1
    assert c["tpr"] == 0.5 and c["tnr"] == 0.5 and c["agreement"] == 0.5


def test_bootstrap_ci_is_deterministic_and_sane():
    vals = [True] * 8 + [False] * 2
    r1 = bootstrap_ci(vals, n_boot=500, seed=1)
    r2 = bootstrap_ci(vals, n_boot=500, seed=1)
    assert r1 == r2
    assert r1["lo"] is not None and r1["hi"] is not None
    assert r1["lo"] <= r1["mean"] <= r1["hi"]


def test_judge_human_report():
    judge = {"r1": {"R1": "PASS", "R2": "FAIL"}, "r2": {"R1": "FAIL", "R2": "FAIL"}}
    human = {"r1": {"R1": "PASS", "R2": "PASS"}, "r2": {"R1": "FAIL", "R2": "FAIL"}}
    rep = judge_human_report(judge, human)
    assert set(rep) == {"R1", "R2"}
    assert rep["R1"]["agreement"] == 1.0
    assert rep["R2"]["agreement"] == 0.5
    assert rep["R2"]["tpr"] == 0.0 and rep["R2"]["tnr"] == 1.0
