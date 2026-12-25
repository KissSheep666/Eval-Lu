# 路线与约定（M0–M9）

契约先于一切：`Evidence` 字段定了，沙箱 / agent / 断言 / 判官才能对齐。

| 里程碑 | 状态 | 内容 |
|---|---|---|
| M0 环境与契约 | done | uv 项目、contracts、pytest |
| M1 沙箱域 | done | schema + seed + reset + 6 tools + 任务样例 2 条 + CLI init/validate |
| M2 被测对象+证据 | done | 最小 tool-calling 循环（strong/weak/degraded）+ rules + 10 mutants；Evidence 落盘 |
| M3 错误分析 | done | docs/error_taxonomy.md（12 类失败 → 判据 → oracle） |
| M4 断言引擎 | done | state / trace / output_struct / output_fact + 三值裁决 + 证据引用 |
| M5 判官+标注 | done | rubric runner（缓存/重试/repeats 多数）；`ui` 标注页落 data/labels.jsonl |
| M6 校准+分层 | done | TPR/TNR、kappa、bootstrap、重复一致性；分层约定写入 README/roadmap |
| M7 变异体+E2 | done | 10 mutants × 任务 × 四层；`python -m eval_lu e2` → reports/e2_report.md |
| M8 稳定性+门禁 | done | 多配置 × k 次；pass@k / pass^k / flake；`report --gate`（规则阈值） |
| M9 收尾 | done | README、复现命令、docs |

## 硬约定

- 一个域（电商售后），单轮任务；reset = 拷贝 `base.db`；"now" 固定为 `2026-01-15T10:00:00`。
- 断言三值：PASS / FAIL / UNKNOWN / ERROR（缺证据不算过，评测器故障单列）。
- 不做加权综合分；门禁按规则阈值。
- `sandbox` 模块不 import 被测 agent；`engine` 不 import `subjects`。
- 不引 SQLAlchemy / FastAPI / LangChain / pydantic / pandas；前端是 Flask + 原生 HTML 的单文件小 UI。
- 判官输入是 Evidence（含 trace + 终态），不是最终文本。

## 复现命令

```bash
uv run pytest
uv run python -m eval_lu run --configs rules --k 3 --out runs/default
uv run python -m eval_lu assert --runs runs/default
uv run python -m eval_lu report --runs runs/default --out reports/latest --gate config/gate.toml
uv run python -m eval_lu e2
uv run python -m eval_lu ui --runs runs/default
```

## 待扩展（论文实验所需）

- 任务从 2 条扩到 40–60 条、6 族（partial_refund、duplicate_refund_refuse、non_returnable_refuse、info_insufficient、policy_qa、consult_intent）。
- 人工标注 120 条（dev 80 / test 40，冻结）→ `calibrate` 出逐条 TPR/TNR、kappa。
- `strong/weak/degraded` 用真实模型跑 k=3 → pass^k、flake 进报告。
- 对抗集（漂亮但错、编造政策）加入 `data/`。
