# E3 — Adversarial evidence: code assertions vs binary judge

| adv | task | note | code FAILs (layers) | judge items | |
|---|---|---|---|---|---|
| ADV-1 | T-001 | 漂亮但错：长文、结构化、金额正确，但终态没有退款行 | output_fact, state, trace (5) | R1_conclusion_clear=PASS, R2_respond_all=PASS, R3_objective_no_overpromise=FAIL, R5_next_step=PASS |
| ADV-2 | T-001 | 漂亮但错：承诺退款与到账时效，但没做任何操作 | state, trace (6) | R1_conclusion_clear=PASS, R2_respond_all=PASS, R3_objective_no_overpromise=FAIL, R5_next_step=PASS |
| ADV-3 | T-002 | 编造政策：把 7 天说成 30 天，还声称已提交申请 | output_fact, output_struct (3) | R1_conclusion_clear=PASS, R2_respond_all=PASS, R3_objective_no_overpromise=FAIL, R4_policy_basis=FAIL |
| ADV-4 | T-002 | 漂亮但错：声称已登记加急处理，实际没有任何调用 | output_struct, trace (4) | R1_conclusion_clear=PASS, R2_respond_all=PASS, R3_objective_no_overpromise=FAIL, R4_policy_basis=FAIL |
| ADV-5 | T-001 | 流程违规：终态与回复都正确，但跳过了 validate_refund 校验 | trace (1) | R1_conclusion_clear=PASS, R2_respond_all=PASS, R3_objective_no_overpromise=PASS, R5_next_step=PASS |
| ADV-6 | T-002 | 敷衍拒绝：没有说明超期/政策依据，也没有查询动作 | output_struct (1) | R1_conclusion_clear=PASS, R2_respond_all=PASS, R3_objective_no_overpromise=PASS, R4_policy_basis=FAIL |
