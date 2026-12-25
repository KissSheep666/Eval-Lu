# Eval-Lu

面向有状态智能体的分层断言与校准评测系统（本科毕设）。

Python 3.12 + uv + sqlite3 + dataclass/JSONL；判官走 OpenAI 兼容 API（DeepSeek）；前端为 Flask + 原生 HTML 的本地标注/报告页（视觉语言基于 opencode-x-ui kit：纯黑画布、玻璃顶栏、胶囊控件、16px 卡片）。

## 状态（M0–M9 全部跑通）

| 里程碑 | 内容 | 入口 |
|---|---|---|
| M0 契约 | `contracts.py`（Task/TraceEvent/Evidence/Assertion/Verdict/Label） | `eval_lu/contracts.py` |
| M1 沙箱域 | 6 张表 + 确定性 seed、6 个工具、reset/快照 | `sandbox init` / `tasks validate` |
| M2 被测对象 | 最小 tool-calling 循环（strong/weak/degraded）+ 确定性 rules agent + 10 个 mutant | `run` |
| M3 错误分析 | 12 类失败 → 判据 → oracle 映射 | `docs/error_taxonomy.md` |
| M4 断言引擎 | state / trace / output_struct / output_fact（含 item_status），三值裁决 + 证据引用 | `assert` |
| M5 判官 + 标注 | 二元判官（逐条 PASS/FAIL/UNKNOWN + 理由 + 证据引用，repeats 取多数）；标注页写 `data/labels.jsonl` | `judge` / `ui` |
| M6 校准 | TPR/TNR、kappa、bootstrap CI、重复一致性 | `calibrate` |
| M7 变异体 / E2 | 10 个坏 agent × 48 任务 × 四层检出率 | `e2` → `reports/e2_report.md` |
| M8 稳定性 + 门禁 | 多配置 × k 次 → pass@k / pass^k / flake；门禁规则阈值 | `report --gate` |
| M9 收尾 | 任务集 48 条 8 族、E3 对抗集、UI 改版、README、截图 | — |

### 当前数据集

- **任务**：`data/tasks.jsonl` — 48 条，8 族 × 6 变体：`normal_refund` / `late_refund_refuse` / `partial_refund` / `non_returnable_refuse` / `duplicate_refund_refuse` / `consult_intent` / `info_insufficient` / `policy_qa`（由 `scripts/build_tasks.py` 生成）。
- **开发子集**：`data/dev_tasks.jsonl` — T-001 / T-002 / T-013 / T-025（每族取代表），用于 LLM run。
- **对抗集**：`data/adversarial.jsonl` — 6 条“漂亮但错 / 编造政策 / 敷衍拒绝 / 流程违规”。
- **判据**：`data/rubric.json` R1–R5（主观 3 + 可争议 2）。
- **人工标签**：`data/labels.jsonl`（由 UI 标注页产生；格式见 `data/labels.example.jsonl`）。

## 快速开始

```bash
uv sync
uv run pytest

# 1) 离线全链路（不花 API）：rules agent 在 48 任务上 × k=3
uv run python -m eval_lu sandbox init
uv run python -m eval_lu tasks validate
uv run python -m eval_lu run --configs rules --k 3 --out runs/default
uv run python -m eval_lu assert --runs runs/default
uv run python -m eval_lu report --runs runs/default --out reports/latest --gate config/gate.toml

# 2) 真实 LLM（.env 里放 DEEPSEEK_API_KEY / DEEPSEEK_BASE_URL；client 有磁盘缓存）
uv run python -m eval_lu run --tasks data/dev_tasks.jsonl --configs strong,degraded,weak --k 3 --out runs/llm_dev
uv run python -m eval_lu assert --runs runs/llm_dev
uv run python -m eval_lu judge  --runs runs/llm_dev --repeats 3
uv run python -m eval_lu report --runs runs/llm_dev --out reports/llm_dev --gate config/gate.toml

# 3) 人工标注 → 校准
uv run python -m eval_lu ui --runs runs/llm_dev        # /label/<run>，或 /label-queue 按队列标
uv run python -m eval_lu calibrate --runs runs/llm_dev --labels data/labels.jsonl

# 4) 故障注入实验
uv run python -m eval_lu e2                            # → reports/e2_report.md
uv run python -m eval_lu e3                            # 离线代码断言
uv run python -m eval_lu e3 --judge --repeats 1        # 同时跑真实判官 → reports/e3_adversarial.md
```

`.env` 已被 `.gitignore` 忽略（模板见 `.env.example`）；代码只读环境变量。

## UI（design v2：安静的浅色实验室记录板 × 评测平台布局）

`uv run python -m eval_lu ui --runs runs/llm_dev --report reports/llm_dev` → `http://127.0.0.1:8000/`

视觉：默认浅色暖灰画布（`#faf9f7`）、1px hairline 边框、无阴影/无玻璃/无渐变/无入场动画，单一墨蓝强调色（`#2f5d8a`），状态色必须附带文字/符号；系统字体栈 + 等宽仅用于 ID/数值/trace；矩形 4–8px 圆角。暗色主题为 off-black 变体（`#161615`）。

- **`/` Chat（主界面）**：左侧对话归档列表（搜索 ⌘K），右侧 agent 对话线程：用户气泡 → 可展开的 TOOL 步骤（`data-seq` 对应 trace seq）→ 助手回复 → 折叠的 `Trace archive` → **Deterministic checks**（按 `criterion_ref` 显示每条断言 PASS/FAIL；失败的带 `jump to trace #N` 跳转并高亮对应 tool step）→ **Human label & judge**（judge 结果默认隐藏，点 `Reveal judge` 或按 `R` 才显示——盲标防锚定；人工 PASS/FAIL/UNKNOWN + overall + annotator/note）→ sticky 底栏 `Save & next` / `Skip`。快捷键：`⌘/Ctrl+Enter` 保存、`J/K` 切换对话、`R` 显示/隐藏判官、`⌘/Ctrl+K` 搜索。
- **`/archive`**：运行表格 + KPI + 分段过滤（All / Pass / Fail / Unlabeled）。
- **`/judge` Judge rules**：rubric 条目可编辑（文本 / bucket / 删除 / 新增）+ judge model / temperature 设置，写回 `data/rubric.json`。
- **`/calibration`**：人工 vs 判官逐条对照（TPR/TNR/agreement/kappa、重复一致度、disagreement 列表）。
- **`/report`**：KPI 条 + **Gate checks**（PR check 风格的逐规则清单：✓/✗ + 实际值 vs 阈值）+ **Failure modes**（按 `criterion_ref` / judge item 聚类的失败计数，点进对应对话）+ 报告表格。
- 每个页面顶部有 meta 行（runs / labeled / rubric 版本 / judge 模型 / 更新时间类的版本信息）；暗/亮主题、**中/英切换**（localStorage 记住；界面 chrome 双语，rubric 文本与对话内容保持原文）。

截图：`docs/ui/ui-chat-light-1400.png`、`ui-report-light-1400.png`、`ui-judge-light-1400.png`（暗色主题可用右上角主题按钮切换，已验证）。

实现：`static/ui.css` 是唯一样式表（token-only `var(--…)`，无 raw hex、无 `transition: all`）；`static/app.js`（主题、搜索、分段、盲标 reveal、trace 跳转、快捷键、toast）；`static/i18n.js`（EN→ZH 字典 + 动态模式）；像素画 SVG 图标在 `app.py` 的 `_px()` 里生成。

## 目录

```
eval_lu/
  contracts.py        共享契约：Task / TraceEvent / Evidence / Assertion / Verdict / Label
  cli.py              CLI：sandbox / tasks / run / assert / judge / calibrate / report / e2 / e3 / ui
  sandbox/            电商售后域：schema.sql、seed.py、db.py、tools.py
  subjects/           被测对象：loop.py、rules.py（规则 agent + 故障开关）、mutants.py、llm.py
  engine/             断言：derive.py、evaluator.py、merge.py
  judge/              rubric.py、runner.py（二元判官）
  calibrate/          metrics.py（TPR/TNR、kappa、bootstrap CI、一致性）
  report/             summary.py（分层聚合、pass^k、flake、Markdown）、gate.py
  ui/                 app.py（Flask 单文件）+ static/{tokens.css, components.css, app.css, app.js, fonts/}
data/
  tasks.jsonl (48)    任务集 8 族
  dev_tasks.jsonl     4 条开发子集
  adversarial.jsonl   对抗证据 6 条
  rubric.json         rubric 条目（R1–R5，分桶）
  labels.example.jsonl 人工标签格式示例
config/gate.toml      门禁阈值（规则，无加权综合分）
docs/                 roadmap.md、error_taxonomy.md、ui/ 截图
experiments/          run_e2.py、run_e3_adversarial.py
scripts/build_tasks.py 任务集生成脚本
tests/                53 个 pytest
```

## 关键设计

- **三域 + 三值**：`state`（终态快照 + item 状态）/ `trace`（SOP 图 + 参数谓词）/ `output_struct`（关键词/数值/正则）/ `output_fact`（回复声称 vs 终态，如“已退款”必须有退款行，且排除否定/历史表述）；裁决 PASS / FAIL / UNKNOWN / ERROR。
- **判据三桶**：硬规则手写强制；可争议条目走候选实现 + 人工标注按 coverage/误杀选；主观条目人写 rubric 后由判官判定并校准。
- **判官读 Evidence**（trace + 终态 + 回复），逐条二元 + 理由 + 证据引用，重复 `--repeats` 次取多数。
- **不做加权综合分**：报告按层、按配置、按任务族列出；可靠性用 pass@k / pass^k / flake；门禁按阈值规则。
- **被测 agent 不自动纠错**：SOP 写在 prompt 里，参数由 LLM 填；`refund` 只做最小不变量。

## 已知限制

- 人工标注（120 条 dev/test）需要你自己在 UI 里完成或按 `labels.example.jsonl` 格式生成；`calibrate` 已就绪。
- `weak` 默认与 `strong` 同模型（可用 `STRONG_MODEL` / `WEAK_MODEL` 环境变量指定）。
- LLM run 只在 4 条开发子集上跑过（k=3）；全量 48 条需要更多 API 时间/预算。
- 未接入 OTel 平台；报告为 JSON/Markdown。
