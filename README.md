# Eval-Lu

面向有状态智能体的分层断言与校准评测系统（本科毕设）。

Python 3.12 + uv + sqlite3 + dataclass/JSONL；判官走 OpenAI 兼容 API（DeepSeek）；前端为 Flask + 原生 HTML 的本地标注/报告页。

## 状态（M0–M9 已跑通）

| 里程碑 | 内容 | 入口 |
|---|---|---|
| M0 契约 | `contracts.py`（Task/TraceEvent/Evidence/Assertion/Verdict/Label） | `eval_lu/contracts.py` |
| M1 沙箱域 | 6 张表 + 确定性 seed、6 个工具、reset/快照、任务样例 | `sandbox init` / `tasks validate` |
| M2 被测对象 | 最小 tool-calling 循环（strong/weak/degraded）+ 确定性 rules agent + 10 个 mutant；Evidence 落盘 | `run` |
| M3 错误分析 | 失败分类 → 判据映射表 | `docs/error_taxonomy.md` |
| M4 断言引擎 | state / trace / output_struct / output_fact，三值裁决 + 证据引用 | `assert` |
| M5 判官 + 标注 | 二元判官（逐条 PASS/FAIL/UNKNOWN + 理由 + 证据引用，重复 3 次取多数）；标注页 | `judge` / `ui` |
| M6 校准 | 人工标签上的 TPR/TNR、kappa、一致度；数据集分层约定 | `calibrate` |
| M7 变异体 / E2 | 10 个坏 agent × 2 任务，按层（state/trace/out_struct/out_fact）统计检出 | `e2` |
| M8 稳定性 + 门禁 | 多配置 × k 次 → pass@k / pass^k / flake；门禁按规则阈值（无加权总分） | `report --gate` |
| M9 收尾 | README、复现命令、文档 | 本文件 |

## 快速开始

```bash
uv sync
uv run pytest

# 1) 离线全链路（不花 API）：规则 agent × k=3
uv run python -m eval_lu sandbox init
uv run python -m eval_lu tasks validate
uv run python -m eval_lu run --configs rules --k 3 --out runs/default
uv run python -m eval_lu assert --runs runs/default
uv run python -m eval_lu report --runs runs/default --out reports/latest --gate config/gate.toml

# 2) 真实 LLM（.env 里放 DEEPSEEK_API_KEY / DEEPSEEK_BASE_URL）
uv run python -m eval_lu run --configs strong,weak,degraded --k 3 --out runs/llm
uv run python -m eval_lu assert --runs runs/llm
uv run python -m eval_lu judge  --runs runs/llm --repeats 3
uv run python -m eval_lu calibrate --runs runs/llm --labels data/labels.jsonl
uv run python -m eval_lu report --runs runs/llm --out reports/llm --gate config/gate.toml

# 3) 故障注入实验 E2（离线）
uv run python -m eval_lu e2     # → reports/e2_report.md

# 4) 本地 UI：标注页（/label/<run>）、报告页（/report）、证据页（/evidence/<run>）
uv run python -m eval_lu ui --runs runs/llm
```

`.env` 已被 `.gitignore` 忽略（模板见 `.env.example`）；代码只读环境变量，换 key 不用改代码。

## 目录

```
eval_lu/
  contracts.py        共享契约：Task / TraceEvent / Evidence / Assertion / Verdict / Label
  cli.py              CLI：sandbox / tasks / run / assert / judge / calibrate / report / e2 / ui
  sandbox/            电商售后域：schema.sql、seed.py、db.py、tools.py（6 工具 + OpenAI schema）
  subjects/           被测对象：loop.py（最小 tool-calling 循环）、rules.py（确定性规则 agent + 故障开关）、mutants.py、llm.py（带缓存/重试的 LLMClient）
  engine/             断言：derive.py（按任务生成断言套件）、evaluator.py（四类作用域）、merge.py（三值合并，无加权分）
  judge/              rubric.py（条目分桶）、runner.py（二元判官，读 Evidence 而不仅是回复）
  calibrate/          metrics.py（TPR/TNR、kappa、bootstrap CI、重复一致性）
  report/             summary.py（分层聚合、pass^k、flake、Markdown）、gate.py（规则阈值）
  ui/                 app.py（Flask 单文件：标注页 / 报告页 / 证据详情）
data/
  tasks.jsonl         任务样例（T-001 normal_refund、T-002 late_refund_refuse）
  rubric.json         判官 rubric 条目（R1–R5，分桶）
  sandbox/base.db     生成物（不入库；首次 run/validate 自动建）
config/gate.toml      门禁阈值（规则，无加权综合分）
docs/                 roadmap.md、error_taxonomy.md
experiments/run_e2.py E2 故障注入实验
tests/                45 个 pytest
runs/                 运行产物（不入库）
reports/              生成的报告
```

## 关键设计

- **三域 + 三值**：`state`（终态快照）/ `trace`（SOP 图 + 参数谓词）/ `output_struct`（关键词/数值/正则）/ `output_fact`（回复声称 vs 终态，如“已退款”必须有退款行）；裁决 PASS / FAIL / UNKNOWN / ERROR，缺证据不算过。
- **判据三桶**：硬规则手写强制（不进筛选）；可争议条目走候选实现 + 人工标注按 coverage/误杀选；主观条目人写 rubric 后由判官判定并校准。
- **判官读 Evidence**（trace + 终态 + 回复），逐条二元 + 理由 + 证据引用，重复 `--repeats` 次取多数。
- **不做加权综合分**：报告按层、按配置、按任务族列出；可靠性用 pass@k / pass^k / flake；门禁按阈值规则。
- **被测 agent 不做自动纠错**：工具顺序由 prompt 里的 SOP 引导，参数由 LLM 填；`refund` 只做最小不变量，不校验窗口与顺序——留给断言抓。

## 已知限制

- 任务样例 2 条（族：正常退款、超期拒绝），需按 `docs/error_taxonomy.md` 扩到 40–60 条与 6 族。
- 判官校准（`calibrate`）需要先有人工标注 `data/labels.jsonl`（用 UI 标注页生成）。
- `weak` 默认与 `strong` 同模型（可分别用 `STRONG_MODEL` / `WEAK_MODEL` 环境变量指定）。
- 暂未接入 OTel 平台与大 UI；报告为 JSON/Markdown。
