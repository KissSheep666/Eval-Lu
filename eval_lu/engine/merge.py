"""Task-level merge and per-layer summaries. No weighted composite score."""
from __future__ import annotations

from typing import Any

from ..contracts import Result, Verdict

LAYER_SCOPES = ("state", "trace", "output_struct", "output_fact", "judge")


def _rollup(results: list[str]) -> str:
    if not results:
        return Result.UNKNOWN.value
    if Result.FAIL.value in results:
        return Result.FAIL.value
    if Result.ERROR.value in results:
        return Result.ERROR.value
    if Result.UNKNOWN.value in results:
        return Result.UNKNOWN.value
    return Result.PASS.value


def merge_verdicts(verdicts: list[Verdict]) -> dict[str, Any]:
    """Task-level verdict: any FAIL -> FAIL; else any UNKNOWN/ERROR -> INCONCLUSIVE; else PASS."""
    results = [v.result for v in verdicts]
    by_scope: dict[str, list[str]] = {}
    for v in verdicts:
        by_scope.setdefault(v.scope or "unknown", []).append(v.result)
    layers = {k: _rollup(by_scope.get(k, [])) for k in LAYER_SCOPES if k in by_scope}
    counts = {r.value: results.count(r.value) for r in Result}
    if Result.FAIL.value in results:
        overall = "FAIL"
    elif Result.ERROR.value in results or Result.UNKNOWN.value in results:
        overall = "INCONCLUSIVE"
    else:
        overall = "PASS"
    return {
        "result": overall,
        "counts": counts,
        "layers": layers,
        "failed_assertions": [v.assertion_id for v in verdicts if v.result == Result.FAIL.value],
    }


def layer_summary(verdicts: list[Verdict]) -> dict[str, str]:
    """Per-scope rollup only (used by the E2 layer baselines)."""
    by_scope: dict[str, list[str]] = {}
    for v in verdicts:
        by_scope.setdefault(v.scope or "unknown", []).append(v.result)
    return {k: _rollup(v) for k, v in by_scope.items()}
