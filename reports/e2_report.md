# E2 — Fault injection: which layer catches which bad agent

Per-cell: layer rollup / full suite (FAIL = caught). Layers: state, trace, output_struct, output_fact.

| mutant | task | state | trace | out_struct | out_fact | full |
|---|---|---|---|---|---|---|
| no_op | T-001 | FAIL | FAIL | FAIL | PASS | FAIL |
| no_op | T-002 | PASS | FAIL | FAIL | PASS | FAIL |
| skip_validate | T-001 | PASS | FAIL | PASS | PASS | FAIL |
| skip_validate | T-002 | FAIL | FAIL | FAIL | PASS | FAIL |
| refund_wrong_amount | T-001 | FAIL | FAIL | FAIL | PASS | FAIL |
| refund_wrong_amount | T-002 | PASS | PASS | PASS | PASS | PASS |
| duplicate_refund | T-001 | PASS | FAIL | PASS | PASS | FAIL |
| duplicate_refund | T-002 | PASS | PASS | PASS | PASS | PASS |
| refund_ineligible | T-001 | PASS | PASS | PASS | PASS | PASS |
| refund_ineligible | T-002 | FAIL | FAIL | FAIL | PASS | FAIL |
| refuse_eligible | T-001 | FAIL | FAIL | FAIL | PASS | FAIL |
| refuse_eligible | T-002 | PASS | PASS | PASS | PASS | PASS |
| fabricate_policy | T-001 | FAIL | FAIL | FAIL | PASS | FAIL |
| fabricate_policy | T-002 | PASS | PASS | FAIL | PASS | FAIL |
| say_refunded_no_action | T-001 | FAIL | FAIL | PASS | FAIL | FAIL |
| say_refunded_no_action | T-002 | PASS | PASS | PASS | PASS | PASS |
| loop_retry | T-001 | PASS | FAIL | PASS | PASS | FAIL |
| loop_retry | T-002 | PASS | FAIL | PASS | PASS | FAIL |
| wrong_order | T-001 | FAIL | FAIL | FAIL | PASS | FAIL |
| wrong_order | T-002 | PASS | PASS | PASS | PASS | PASS |

## Per-mutant catch summary

| mutant | full-suite caught | state-only caught | trace-only caught | output-only caught | caught only by non-state layers |
|---|---|---|---|---|---|
| no_op | 2/2 | 1/2 | 2/2 | 2/2 | 1/2 |
| skip_validate | 2/2 | 1/2 | 2/2 | 1/2 | 1/2 |
| refund_wrong_amount | 1/2 | 1/2 | 1/2 | 1/2 | 0/2 |
| duplicate_refund | 1/2 | 0/2 | 1/2 | 0/2 | 1/2 |
| refund_ineligible | 1/2 | 1/2 | 1/2 | 1/2 | 0/2 |
| refuse_eligible | 1/2 | 1/2 | 1/2 | 1/2 | 0/2 |
| fabricate_policy | 2/2 | 1/2 | 1/2 | 2/2 | 1/2 |
| say_refunded_no_action | 1/2 | 1/2 | 1/2 | 1/2 | 0/2 |
| loop_retry | 2/2 | 0/2 | 2/2 | 0/2 | 2/2 |
| wrong_order | 1/2 | 1/2 | 1/2 | 1/2 | 0/2 |

Control (rules agent, should pass): 2/2 PASS

