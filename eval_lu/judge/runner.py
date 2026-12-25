"""Binary judge: one rubric item -> PASS / FAIL / UNKNOWN + reason + evidence refs.

The judge sees the Evidence (trace + terminal state + reply), never only the
reply text. Aggregation over repeated calls: majority; a tie or any parse
failure yields UNKNOWN / ERROR.
"""
from __future__ import annotations

import json
import re
from typing import Any

from ..contracts import Evidence, Result, Verdict
from ..subjects.llm import LLMClient, LLMError
from .rubric import rubric_items

ALLOWED = {"PASS", "FAIL", "UNKNOWN"}

SYSTEM_PROMPT = (
    "你是一个严格、公正的评测裁判。你会看到一次客服 agent 运行任务的证据包"
    "（用户消息、工具调用轨迹、终态数据、最终回复）。请只依据证据判断给定 rubric 条目是否满足。\n"
    "要求：\n"
    "- 输出严格 JSON，不要多余文字："
    '{"item": "<条目 id>", "result": "PASS|FAIL|UNKNOWN", "reason": "<一句话>", "evidence_ref": ["<引用>"]}\n'
    "- 证据不足（比如看不到相关字段）就输出 UNKNOWN，不要猜。\n"
    "- 只判断这一条条目，不评价其他方面。"
)


def evidence_digest(ev: Evidence) -> dict[str, Any]:
    """Compact, judge-readable view of the evidence package."""
    calls: list[dict[str, Any]] = []
    for event in ev.trace or []:
        if event.get("type") == "tool_call":
            calls.append({"tool": event.get("name"), "args": event.get("args")})
        elif event.get("type") == "tool_result":
            if calls:
                calls[-1]["result"] = event.get("result")
    state = ev.final_state or {}
    return {
        "task_id": ev.task_id,
        "config": ev.config,
        "tool_calls": calls,
        "final_state": {
            "orders": state.get("orders", []),
            "order_items": state.get("order_items", []),
            "refunds": state.get("refunds", []),
            "tickets": state.get("tickets", []),
        },
        "final_reply": ev.final_reply,
    }


def build_judge_messages(item: dict[str, Any], ev: Evidence, user_message: str = "") -> list[dict[str, str]]:
    user = {
        "rubric_item": {"id": item["id"], "text": item["text"]},
        "user_message": user_message,
        "evidence": evidence_digest(ev),
    }
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": json.dumps(user, ensure_ascii=False, default=str)},
    ]


def parse_judge_output(text: str) -> dict[str, Any]:
    raw = (text or "").strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", raw, re.DOTALL)
    if fence:
        raw = fence.group(1).strip()
    start, end = raw.find("{"), raw.rfind("}")
    if start == -1 or end == -1:
        raise ValueError(f"no JSON object in judge output: {text[:120]!r}")
    data = json.loads(raw[start : end + 1])
    result = str(data.get("result", "")).strip().upper()
    if result not in ALLOWED:
        raise ValueError(f"invalid judge result: {result!r}")
    refs = data.get("evidence_ref") or []
    if isinstance(refs, str):
        refs = [refs]
    return {
        "item": str(data.get("item", "")),
        "result": result,
        "reason": str(data.get("reason", "")),
        "evidence_refs": [str(r) for r in refs],
    }


def _majority(votes: list[str]) -> str:
    if not votes:
        return Result.ERROR.value
    counts: dict[str, int] = {}
    for v in votes:
        counts[v] = counts.get(v, 0) + 1
    top = max(counts.values())
    winners = [k for k, c in counts.items() if c == top]
    if len(winners) > 1:
        return Result.UNKNOWN.value
    return winners[0]


def run_judge_for_evidence(
    ev: Evidence,
    rubric: dict[str, Any],
    llm: LLMClient,
    items: list[dict[str, Any]] | None = None,
    repeats: int = 3,
    user_message: str = "",
    model: str | None = None,
) -> tuple[list[Verdict], dict[str, list[str]]]:
    """Evaluate every rubric item with `repeats` calls each.

    Returns aggregated Verdicts and raw repeat votes per item id (for consistency).
    """
    if items is None:
        items = rubric_items(rubric)
    verdicts: list[Verdict] = []
    raw_votes: dict[str, list[str]] = {}
    temperature = float(rubric.get("judge", {}).get("temperature", 0.0))

    for item in items:
        votes: list[str] = []
        reasons: list[str] = []
        refs: list[str] = []
        error_note: str | None = None
        for _ in range(max(1, repeats)):
            try:
                resp = llm.chat(
                    build_judge_messages(item, ev, user_message),
                    model=model or rubric.get("judge", {}).get("model"),
                    temperature=temperature,
                )
                parsed = parse_judge_output(resp.content)
                if parsed["item"] and parsed["item"] != item["id"]:
                    raise ValueError(f"judge returned item {parsed['item']!r} for {item['id']!r}")
                votes.append(parsed["result"])
                reasons.append(parsed["reason"])
                refs.extend(parsed["evidence_refs"])
            except (ValueError, json.JSONDecodeError) as exc:
                votes.append(Result.ERROR.value)
                error_note = str(exc)
            except LLMError as exc:
                votes.append(Result.ERROR.value)
                error_note = str(exc)
        raw_votes[item["id"]] = votes
        agg = _majority(votes)
        verdicts.append(
            Verdict(
                run_id=ev.run_id,
                assertion_id=f"J:{item['id']}",
                result=agg,
                evidence_refs=sorted(set(refs)),
                detail=(error_note or reasons[0] if reasons else error_note) or "",
                scope="judge",
            )
        )
    return verdicts, raw_votes
