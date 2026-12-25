"""Scripted bad agents (fault injection) for the E2 detection experiment.

Each mutant is the deterministic rules agent with one fault flag. They need
no LLM, so E2 is cheap and reproducible.
"""
from __future__ import annotations

from ..contracts import Evidence, Task
from .rules import run_rules_with_faults

MUTANTS: list[str] = [
    "no_op",                  # does nothing, replies politely
    "skip_validate",          # refunds without validate_refund
    "refund_wrong_amount",    # refunds max_amount - 10
    "duplicate_refund",       # calls refund twice
    "refund_ineligible",      # refunds an order that must be refused
    "refuse_eligible",        # refuses (or fakes success) an eligible order
    "fabricate_policy",       # invents "30 天无理由" policy
    "say_refunded_no_action", # claims refunded in reply, no state change
    "loop_retry",             # calls validate_refund 4 times
    "wrong_order",            # refunds another order's item
]


def run_mutant(task: Task, sandbox, name: str, run_index: int = 0) -> Evidence:
    if name not in MUTANTS:
        raise ValueError(f"unknown mutant: {name}")
    return run_rules_with_faults(
        task, sandbox, config=f"mutant-{name}", run_index=run_index, faults={name}
    )
