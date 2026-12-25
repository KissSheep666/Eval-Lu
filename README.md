# Eval-Lu

面向有状态智能体的分层断言与校准评测系统（本科毕设）。

Python 3.12 + uv + sqlite3 + dataclass/JSONL；判官走 OpenAI 兼容 API（DeepSeek）。

## 进度

- **M0 环境与契约**：项目骨架、`contracts.py`、pytest。
- **M1 沙箱域**：电商售后域 schema + 确定性 seed、6 个工具、任务样例 2 条、`sandbox init` / `tasks validate`。
- 下一步（M2）：被测 agent 最小循环 + 证据收集（见 `docs/roadmap.md`）。

## 快速开始

```bash
uv sync
uv run pytest
uv run python -m eval_lu sandbox init        # 生成 data/sandbox/base.db
uv run python -m eval_lu tasks validate      # 校验 data/tasks.jsonl
uv run python -m eval_lu sandbox show        # 打印规范化终态快照
```

`.env` 里放 `DEEPSEEK_API_KEY` / `DEEPSEEK_BASE_URL`（已被 `.gitignore` 忽略；模板见 `.env.example`）。

## 目录

```
eval_lu/
  contracts.py          共享契约：Task / TraceEvent / Evidence / Assertion / Verdict / Label
  cli.py                CLI 入口（python -m eval_lu）
  sandbox/
    schema.sql          orders / order_items / products / refund_policies / refunds / tickets / env_meta
    seed.py             确定性种子数据（固定 "now" = 2026-01-15T10:00:00）
    db.py               build_base / reset（拷贝快照）/ snapshot_state / state_hash
    tools.py            6 个工具 + dispatcher + OpenAI tool schema
data/
  tasks.jsonl           任务样例（T-001 normal_refund, T-002 late_refund_refuse）
  rubric.json           判官 rubric 条目（R1..R5）
  sandbox/base.db       生成物（不入库）
tests/                  pytest
config/gate.toml        门禁阈值草案
docs/roadmap.md         里程碑与约定
runs/                   运行产物（不入库）
```

## 域与工具（M1）

- 表：products(8)、refund_policies(5)、orders(7)、order_items(9)、refunds(2)、tickets(0)、env_meta(now, schema_version)
- 工具：`get_order` `get_product` `get_policy` `validate_refund` `refund` `create_ticket`
- 设计要点：工具顺序由 SOP 引导、**参数由 LLM 填**；`refund` 只做最小不变量（存在、未退过、金额不超项总额），**不校验窗口/顺序**——这些由轨迹/终态断言判定。
- `reset` = 拷贝 `base.db`，状态哈希确定。
