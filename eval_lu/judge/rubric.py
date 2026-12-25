"""Rubric loading. Items have three buckets: hard_rule / contested / subjective_judge.

Only contested and subjective_judge items go to the binary judge; hard rules live
in deterministic assertions (engine) and are never filtered by EvalGen-style selection.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_RUBRIC = ROOT / "data" / "rubric.json"


def load_rubric(path: str | Path | None = None) -> dict[str, Any]:
    with open(path or DEFAULT_RUBRIC, encoding="utf-8") as fh:
        return json.load(fh)


def rubric_items(rubric: dict[str, Any], ids: list[str] | None = None) -> list[dict[str, Any]]:
    items = rubric.get("items", [])
    judgeable = [i for i in items if i.get("bucket", "subjective_judge") != "hard_rule"]
    if ids is None:
        return judgeable
    wanted = set(ids)
    return [i for i in judgeable if i["id"] in wanted]
