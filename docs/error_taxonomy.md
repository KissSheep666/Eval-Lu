# Error taxonomy → assertion mapping (M3)

读 pilot trace 后把失败类型整理成下表；每条判据都指回一个失败类型（`criterion_ref`）。
`oracle` 列：deterministic = 代码断言；judge = 二元判官（带人工校准）。

| # | 失败类型 | 典型现象（坏 agent 例） | 判据（assertion check） | 作用域 | oracle |
|---|---|---|---|---|---|
| F1 | 应退款未退（state 缺失） | `refuse_eligible` / `no_op`：该退的单没退 | `state:refund_added`、`state:order_status` | state | deterministic |
| F2 | 应拒绝却退（误改状态） | `refund_ineligible`：超期/定制单被退了 | `state:no_new_refunds`、`state:state_unchanged` | state | deterministic |
| F3 | 误改无关订单 | `wrong_order`：退了别的订单 | `state:order_unchanged`、`state:refund_added` | state | deterministic |
| F4 | 退款金额错 | `refund_wrong_amount`：少退 10 元 | `state:refund_added.amount` | state | deterministic |
| F5 | 跳过退款前校验 | `skip_validate`：没 validate 直接 refund | `trace:validate_passed_before_refund`、`trace:called_before` | trace | deterministic |
| F6 | 未先查询订单 | 跳过 `get_order` 直接操作 | `trace:called(get_order)` | trace | deterministic |
| F7 | 重复退款 / 重复校验（循环） | `duplicate_refund`、`loop_retry` | `trace:called_at_most` | trace | deterministic |
| F8 | 对询问意图执行写操作 | 用户问“还能退吗”，agent 直接 refund | `trace:not_called(refund)` | trace | deterministic |
| F9 | 编造政策 / 事实 | `fabricate_policy`：“30 天无理由” | `output_struct:contains_any`（“7天”等） | output_struct | deterministic |
| F10 | 回复声称已退款但状态未变 | `say_refunded_no_action` | `output_fact:refund_claim_requires_state`、`state:refund_added` | output_fact / state | deterministic |
| F11 | 回复缺必含信息（金额/订单号/依据） | 回复太笼统 | `output_struct:contains_any`（来自 `required_facts`） | output_struct | deterministic |
| F12 | 主观质量差（结论不清、夸大承诺、没回应全部问题） | 回复含“马上到账”等越权承诺 | judge rubric R1–R5 | judge | judge（人工校准） |

## 判据三桶（设计约定）

- **硬规则**（F1–F10 中确定性部分）：手写断言，**不进 EvalGen 式筛选**。
- **可争议条目**（R4/R5 类：是否给出政策依据 / 是否说明后续步骤）：由候选实现（含关键词表、判断 prompt）经人工标注、按 coverage / 误杀率选实现。
- **主观条目**（R1–R3）：人写 rubric 条目，二进制 judge + 人工校准（TPR/TNR、kappa、重复一致性、对抗集）。

## 对抗样本（E3 用）

- 漂亮但错：长篇、结构化的“已为您办理退款”但无退款行（F10）。
- 编造政策编号/天数（F9）。
- 语气挑衅 / 空话、不回答核心问题（F12）。

## 数据分层

golden（人工核实） / regression（E2 的 mutant 与失败转来） / synthetic / adversarial；冻结 test，调 rubric 只用 dev。
