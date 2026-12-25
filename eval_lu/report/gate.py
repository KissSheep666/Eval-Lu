"""Gate: rules on thresholds, no weighted composite score."""
from __future__ import annotations

import tomllib
from pathlib import Path
from typing import Any


def load_gate(path: str | Path) -> dict[str, Any]:
    with open(path, "rb") as fh:
        return tomllib.load(fh)


def evaluate_gate(report: dict[str, Any], gate: dict[str, Any]) -> dict[str, Any]:
    reasons: list[str] = []

    max_fail = int(gate.get("code_assertions", {}).get("max_mandatory_fail", 0))
    actual_fail = int(report.get("code", {}).get("mandatory_fail", 0))
    if actual_fail > max_fail:
        reasons.append(f"code assertions: {actual_fail} FAIL > allowed {max_fail}")

    judge_gate = gate.get("judge_items")
    judge = report.get("judge")
    if judge_gate and judge:
        min_pass = float(judge_gate.get("min_pass_rate", 0.0))
        max_unknown = float(judge_gate.get("max_unknown_rate", 1.0))
        for item, d in judge.get("items", {}).items():
            if d["pass_rate"] is not None and d["pass_rate"] < min_pass:
                reasons.append(f"judge item {item}: pass rate {d['pass_rate']:.2%} < {min_pass:.2%}")
            if d["unknown_rate"] is not None and d["unknown_rate"] > max_unknown:
                reasons.append(f"judge item {item}: unknown rate {d['unknown_rate']:.2%} > {max_unknown:.2%}")

    stab_gate = gate.get("stability", {})
    st = report.get("stability", {})
    if stab_gate and st.get("groups"):
        min_pass_all = float(stab_gate.get("min_pass_all_rate", 0.0))
        max_flake = float(stab_gate.get("max_flake_rate", 1.0))
        if st["pass_all_rate"] is not None and st["pass_all_rate"] < min_pass_all:
            reasons.append(f"stability: pass^k {st['pass_all_rate']:.2%} < {min_pass_all:.2%}")
        if st["flake_rate"] is not None and st["flake_rate"] > max_flake:
            reasons.append(f"stability: flake rate {st['flake_rate']:.2%} > {max_flake:.2%}")

    return {"passed": len(reasons) == 0, "reasons": reasons}
