# 路线与约定（M0–M9）

契约先于一切：`Evidence` 字段定了，沙箱 / agent / 断言 / 判官才能对齐。

| 里程碑 | 状态 | 内容 |
|---|---|---|
| M0 环境与契约 | done | uv 项目、contracts、pytest |
| M1 沙箱域 | done | schema + seed + reset + 6 tools + 任务样例 2 条 + CLI init/validate |
| M2 被测对象+证据 | next | 最小 tool-calling 循环（≤10 步、不纠错）；strong/weak/degraded/rules；Evidence 落盘 |
| M3 错误分析 | | pilot 50–80 条 → 失败分类 + 判据映射 |
| M4 断言引擎 | | state / trace / output_struct / output_fact + 三值裁决 + 证据引用 |
| M5 判官+标注 | | rubric runner（缓存/重试/重复 3 次）；人工标 120 条（dev80/test40） |
| M6 校准+分层 | | TPR/TNR、kappa、重复一致性；golden/regression/synthetic/adversarial |
| M7 变异体+E2 | | 10–12 个 mutant；四基线对比 |
| M8 稳定性+门禁 | | 3 配置 × k=3；pass^k、flake、gate |
| M9 收尾 | | 图表、README、一键复现 |

## 硬约定

- 一个域（电商售后），单轮任务；reset = 拷贝 `base.db`；"now" 固定为 `2026-01-15T10:00:00`。
- 断言三值：PASS / FAIL / UNKNOWN / ERROR（缺证据不算过，评测器故障单列）。
- 不做加权综合分；门禁按规则阈值。
- `sandbox` 模块不 import 被测 agent；`engine` 不 import `subjects`。
- 不引 SQLAlchemy / FastAPI / LangChain / pydantic / pandas；前端后置（Flask + 原生 HTML）。
- 判官输入是 Evidence（含 trace + 终态），不是最终文本。
