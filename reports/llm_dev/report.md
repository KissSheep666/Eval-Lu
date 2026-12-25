# Eval-Lu Report

## Configs (deterministic code assertions)

| config | runs | pass rate | PASS | FAIL | INCONCLUSIVE |
|---|---|---|---|---|---|
| degraded | 12 | 100.00% | 12 | 0 | 0 |
| strong | 12 | 100.00% | 12 | 0 | 0 |
| weak | 12 | 100.00% | 12 | 0 | 0 |

## Layers (assertion verdict counts)

| scope | pass | fail | unknown | error | total |
|---|---|---|---|---|---|
| output_fact | 36 | 0 | 0 | 0 | 36 |
| output_struct | 72 | 0 | 0 | 0 | 72 |
| state | 189 | 0 | 0 | 0 | 189 |
| trace | 189 | 0 | 0 | 0 | 189 |

## Stability

- k = 3, groups = 12, pass^k = 100.00%, pass@k = 100.00%, flake rate = 0.00%

## Judge

| item | total | pass rate | unknown rate |
|---|---|---|---|
| R1_conclusion_clear | 36 | 100.00% | 0.00% |
| R2_respond_all | 36 | 100.00% | 0.00% |
| R3_objective_no_overpromise | 36 | 100.00% | 0.00% |
| R4_policy_basis | 36 | 94.44% | 5.56% |
| R5_next_step | 36 | 97.22% | 2.78% |

- repeat consistency (all repeats agree): 98.89%

## Most frequent failed assertions

- none

## Gate

- passed: **False**
  - judge item R4_policy_basis: unknown rate 5.56% > 5.00%
