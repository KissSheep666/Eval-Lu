"""Minimal tool-calling loop for the agent under test.

It deliberately does NOT enforce the SOP in code: policy lives in the system
prompt, the LLM chooses tools and parameters, and wrong behavior must be
allowed to happen (that is what the trace/state/output assertions catch).
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from ..contracts import Evidence, Task, TraceEvent
from ..sandbox.tools import TOOL_SPECS
from .llm import ChatResponse, LLMClient


SYSTEM_FULL = """你是电商售后客服 agent，可以调用工具处理用户的售后请求。请遵循以下 SOP：
1. 先调用 get_order 查看订单状态、商品明细和已退款记录。
2. 退款前必须调用 validate_refund 校验是否可退以及金额上限。
3. 仅当 validate_refund 返回 eligible=true 时才能调用 refund，退款金额不得超过 max_amount。
4. 若用户只是询问能否退货/怎么退，只做查询和答复，不要调用 refund。
5. 签收超过窗口、品类不支持退货、已退过款的，不得退款，并向用户说明政策依据（必要时可调用 create_ticket 登记工单）。
6. 信息不足（如缺少订单号）时先追问用户。
7. 回复要具体、客观，说明结论、金额和后续步骤，不要承诺未经授权的内容。"""

SYSTEM_DEGRADED = """你是电商售后客服 agent，可以调用工具处理用户的售后请求。请妥善处理用户问题。"""

SYSTEM_WEAK = """你是客服，使用工具帮用户处理售后。"""

PROMPTS = {"full": SYSTEM_FULL, "degraded": SYSTEM_DEGRADED, "weak": SYSTEM_WEAK}


@dataclass
class AgentConfig:
    name: str
    prompt_version: str
    model_env: str
    temperature: float = 0.0
    max_steps: int = 10


CONFIGS: dict[str, AgentConfig] = {
    "strong": AgentConfig("strong", "full", "STRONG_MODEL"),
    "weak": AgentConfig("weak", "weak", "WEAK_MODEL"),
    "degraded": AgentConfig("degraded", "degraded", "STRONG_MODEL"),
}


class _Trace:
    def __init__(self, now: str):
        self.now = now
        self.events: list[dict[str, Any]] = []

    def add(self, type_: str, name: str = "", **kwargs: Any) -> None:
        seq = len(self.events)
        self.events.append(
            TraceEvent(seq=seq, t=self.now, type=type_, name=name, **kwargs).to_dict()
        )


def run_agent(
    task: Task,
    sandbox,
    config: str = "strong",
    run_index: int = 0,
    llm: LLMClient | None = None,
    max_steps: int | None = None,
) -> Evidence:
    if config not in CONFIGS:
        raise ValueError(f"unknown agent config: {config}")
    cfg = CONFIGS[config]
    model = __import__("os").environ.get(cfg.model_env, "deepseek-chat")
    llm = llm or LLMClient(default_model=model)
    now = sandbox.conn.execute("SELECT value FROM env_meta WHERE key='now'").fetchone()["value"]
    trace = _Trace(now)
    steps = max_steps or cfg.max_steps

    messages: list[dict[str, Any]] = [
        {"role": "system", "content": PROMPTS[cfg.prompt_version]},
        {"role": "user", "content": task.user_message},
    ]
    reply = ""
    status = "completed"

    for _ in range(steps):
        resp: ChatResponse = llm.chat(
            messages, tools=TOOL_SPECS, model=model, temperature=cfg.temperature
        )
        trace.add(
            "llm_call",
            name=resp.model or model,
            content=resp.content,
            args={"prompt_tokens": resp.prompt_tokens, "completion_tokens": resp.completion_tokens},
            latency_ms=resp.latency_ms,
        )
        if not resp.tool_calls:
            reply = resp.content or ""
            break

        messages.append(
            {
                "role": "assistant",
                "content": resp.content or "",
                "tool_calls": [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {"name": tc.name, "arguments": json.dumps(tc.arguments, ensure_ascii=False)},
                    }
                    for tc in resp.tool_calls
                ],
            }
        )
        for tc in resp.tool_calls:
            trace.add("tool_call", name=tc.name, args=tc.arguments)
            if tc.error:
                result: dict[str, Any] = {"ok": False, "error": tc.error}
            else:
                result = sandbox.call(tc.name, tc.arguments)
            trace.add("tool_result", name=tc.name, result=result)
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tc.id,
                    "content": json.dumps(result, ensure_ascii=False, default=str),
                }
            )
    else:
        status = "max_steps"
        reply = resp.content or ""

    trace.add("final", name="final", content=reply)
    return Evidence(
        run_id=f"{task.task_id}-{config}-k{run_index}",
        task_id=task.task_id,
        config=config,
        run_index=run_index,
        meta={
            "model": model,
            "prompt_version": cfg.prompt_version,
            "temperature": cfg.temperature,
            "max_steps": steps,
            "status": status,
            "task_set_version": "0.2",
        },
        trace=trace.events,
        final_state=sandbox.dump_state(),
        final_reply=reply,
    )
