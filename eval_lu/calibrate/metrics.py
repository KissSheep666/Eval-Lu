"""Calibration statistics for the binary judge: TPR/TNR, kappa, consistency, CI.

No numpy/scipy needed; everything here is plain Python.
"""
from __future__ import annotations

import random
from typing import Any


def cohen_kappa(a: list[str], b: list[str], categories: tuple[str, ...] = ("PASS", "FAIL")) -> float | None:
    """Cohen's kappa for two label lists over a fixed category set."""
    n = len(a)
    if n == 0 or len(a) != len(b):
        return None
    p_o = sum(1 for x, y in zip(a, b) if x == y) / n
    p_e = 0.0
    for c in categories:
        p_a = sum(1 for x in a if x == c) / n
        p_b = sum(1 for y in b if y == c) / n
        p_e += p_a * p_b
    if abs(1.0 - p_e) < 1e-12:
        return None
    return (p_o - p_e) / (1.0 - p_e)


def binary_counts(judge: list[str], human: list[str]) -> dict[str, Any]:
    """Judge vs human on binary PASS/FAIL labels.

    - false_fail: judge FAIL on a human PASS
    - missed_fail: judge PASS on a human FAIL
    - TPR = judge PASS | human PASS ; TNR = judge FAIL | human FAIL
    """
    tp = ff = mf = tn = 0
    for j, h in zip(judge, human):
        if h == "PASS":
            if j == "PASS":
                tp += 1
            elif j == "FAIL":
                ff += 1
        elif h == "FAIL":
            if j == "PASS":
                mf += 1
            elif j == "FAIL":
                tn += 1
    tpr = tp / (tp + ff) if (tp + ff) else None
    tnr = tn / (tn + mf) if (tn + mf) else None
    return {
        "n": tp + ff + mf + tn,
        "tp": tp,
        "false_fail": ff,
        "missed_fail": mf,
        "tn": tn,
        "tpr": tpr,
        "tnr": tnr,
        "agreement": (tp + tn) / (tp + ff + mf + tn) if (tp + ff + mf + tn) else None,
        "false_fail_rate": ff / (tp + ff) if (tp + ff) else None,
        "missed_fail_rate": mf / (tn + mf) if (tn + mf) else None,
    }


def bootstrap_ci(values: list[bool], n_boot: int = 2000, seed: int = 0) -> dict[str, float | None]:
    n = len(values)
    if n == 0:
        return {"mean": None, "lo": None, "hi": None}
    rng = random.Random(seed)
    means = []
    for _ in range(n_boot):
        s = sum(1 for _ in range(n) if values[rng.randrange(n)])
        means.append(s / n)
    means.sort()

    def q(p: float) -> float:
        idx = min(len(means) - 1, max(0, int(p * (len(means) - 1))))
        return means[idx]

    return {
        "mean": sum(values) / n,
        "lo": q(0.025),
        "hi": q(0.975),
    }


def consistency(votes: dict[str, list[str]]) -> dict[str, Any]:
    """Repeat-agreement of judge calls: items where all repeats agree."""
    items = [v for v in votes.values() if v]
    if not items:
        return {"items": 0, "all_agree_rate": None}
    agree = sum(1 for v in items if len(set(v)) == 1)
    return {"items": len(items), "all_agree_rate": agree / len(items)}


def judge_human_report(
    judge_by_run: dict[str, dict[str, str]],
    human_by_run: dict[str, dict[str, str]],
) -> dict[str, dict[str, Any]]:
    """Per rubric item metrics. Inputs: run_id -> item_id -> PASS/FAIL."""
    per_item: dict[str, dict[str, Any]] = {}
    for run_id, h_items in human_by_run.items():
        j_items = judge_by_run.get(run_id, {})
        for item_id, h in h_items.items():
            j = j_items.get(item_id)
            if h not in ("PASS", "FAIL") or j not in ("PASS", "FAIL"):
                continue
            per_item.setdefault(item_id, {"judge": [], "human": []})
            per_item[item_id]["judge"].append(j)
            per_item[item_id]["human"].append(h)
    report: dict[str, dict[str, Any]] = {}
    for item_id, d in per_item.items():
        counts = binary_counts(d["judge"], d["human"])
        kappa = cohen_kappa(d["judge"], d["human"])
        report[item_id] = {**counts, "kappa": kappa}
    return report
