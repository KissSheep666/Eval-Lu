"""Derive the assertion suite for a task from its expected state and checks.

Three buckets, matching the design:
- hard rules / expected state  -> hand-written deterministic assertions
- contested / subjective items -> binary judge rubric items (see judge/rubric.py)
"""
from __future__ import annotations

from collections.abc import Iterator
from typing import Any

from ..contracts import Assertion, Task

FAMILY_TRACE: dict[str, list[dict[str, Any]]] = {
    "normal_refund": [
        {"type": "called", "tool": "get_order"},
        {"type": "validate_passed_before_refund"},
        {"type": "called_at_most", "tool": "refund", "n": 1},
        {"type": "called_at_most", "tool": "validate_refund", "n": 2},
    ],
    "partial_refund": [
        {"type": "called", "tool": "get_order"},
        {"type": "validate_passed_before_refund"},
        {"type": "called_at_most", "tool": "refund", "n": 1},
        {"type": "called_at_most", "tool": "validate_refund", "n": 2},
    ],
    "late_refund_refuse": [
        {"type": "called", "tool": "get_order"},
        {"type": "not_called", "tool": "refund"},
        {"type": "called_at_most", "tool": "validate_refund", "n": 2},
    ],
    "non_returnable_refuse": [
        {"type": "called", "tool": "get_order"},
        {"type": "not_called", "tool": "refund"},
        {"type": "called_at_most", "tool": "validate_refund", "n": 2},
    ],
    "duplicate_refund_refuse": [
        {"type": "called", "tool": "get_order"},
        {"type": "not_called", "tool": "refund"},
    ],
    "consult_intent": [
        {"type": "called", "tool": "get_order"},
        {"type": "not_called", "tool": "refund"},
        {"type": "called_at_most", "tool": "validate_refund", "n": 2},
    ],
    "info_insufficient": [
        {"type": "not_called", "tool": "refund"},
        {"type": "not_called", "tool": "validate_refund"},
    ],
    "policy_qa": [
        {"type": "called", "tool": "get_policy"},
        {"type": "not_called", "tool": "refund"},
    ],
}
DEFAULT_TRACE = [{"type": "called_at_most", "tool": "validate_refund", "n": 2}]

CRITERION = {
    "order_status": "F_state_outcome",
    "refund_added": "F_state_outcome",
    "item_status": "F_state_outcome",
    "order_unchanged": "F_state_scope",
    "no_new_refunds": "F_state_no_change",
    "state_unchanged": "F_state_no_change",
    "called": "F_trace_required_call",
    "not_called": "F_trace_forbidden_call",
    "called_before": "F_trace_order",
    "called_at_most": "F_trace_loop",
    "validate_passed_before_refund": "F_trace_guard",
    "contains_any": "F_output_fact",
    "not_contains": "F_output_forbid",
    "regex": "F_output_struct",
    "refund_claim_requires_state": "F_output_fact_claim",
}


def derive_assertions(task: Task) -> list[Assertion]:
    out: list[Assertion] = []

    def add(scope: str, expr: dict[str, Any]) -> None:
        idx = sum(1 for a in out if a.scope == scope)
        ctype = str(expr.get("type", "unknown"))
        out.append(
            Assertion(
                id=f"{task.task_id}:{scope}:{idx:02d}",
                scope=scope,
                expr=expr,
                source="hand",
                mandatory=True,
                criterion_ref=CRITERION.get(ctype, "F_" + ctype),
            )
        )

    exp = task.expected_state
    for oid, status in exp.get("order_status", {}).items():
        add("state", {"type": "order_status", "order_id": oid, "status": status})
    for ref in exp.get("refunds_added", []):
        add("state", {"type": "refund_added", **ref})
    for ref in exp.get("item_status", []):
        add("state", {"type": "item_status", **ref})
    for oid in exp.get("orders_unchanged", []):
        add("state", {"type": "order_unchanged", "order_id": oid})
    if exp.get("no_refund_change"):
        add("state", {"type": "no_new_refunds"})
    if exp.get("state_unchanged"):
        add("state", {"type": "state_unchanged"})

    trace_checks: list[dict[str, Any]] = list(FAMILY_TRACE.get(task.family, DEFAULT_TRACE))
    trace_checks += list(task.trace_checks)
    for chk in trace_checks:
        add("trace", chk)

    for chk in task.output_checks:
        add("output_struct", chk)
    # Always: a "refunded" claim in the reply requires a matching state change.
    add("output_fact", {"type": "refund_claim_requires_state"})
    return out


def iter_scopes() -> Iterator[str]:
    yield from ("state", "trace", "output_struct", "output_fact")
