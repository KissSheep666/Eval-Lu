"""Core data contracts shared by sandbox, subjects, engine, judge, report.

All contracts are plain dataclasses with JSON round-trip helpers so every
artifact on disk is a readable JSONL/JSON record.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any


class Scope(str, Enum):
    """Where an assertion looks for its evidence."""

    STATE = "state"            # terminal state snapshot
    TRACE = "trace"            # ordered tool-call events
    OUTPUT_STRUCT = "output_struct"  # structure/format of the final reply
    OUTPUT_FACT = "output_fact"      # facts in the final reply vs. state/policies


class Result(str, Enum):
    """Three-valued verdict. Missing evidence is UNKNOWN, never PASS."""

    PASS = "PASS"
    FAIL = "FAIL"
    UNKNOWN = "UNKNOWN"
    ERROR = "ERROR"            # the evaluator itself failed, not the agent


def _from_dict(cls, data: dict[str, Any]):
    """Build a dataclass from a dict, ignoring unknown keys."""
    names = {f.name for f in cls.__dataclass_fields__.values()}  # type: ignore[attr-defined]
    return cls(**{k: v for k, v in data.items() if k in names})


@dataclass
class Task:
    task_id: str
    family: str
    user_message: str
    env_snapshot: str = "base"
    expected_state: dict[str, Any] = field(default_factory=dict)
    allowed_desc: str = ""
    required_facts: list[str] = field(default_factory=list)
    rubric_items: list[str] = field(default_factory=list)
    output_checks: list[dict[str, Any]] = field(default_factory=list)
    trace_checks: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Task":
        return _from_dict(cls, data)


@dataclass
class TraceEvent:
    seq: int
    t: str
    type: str                          # llm_call | tool_call | tool_result | final
    name: str = ""
    args: dict[str, Any] | None = None
    result: Any = None
    latency_ms: float | None = None
    content: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "TraceEvent":
        return _from_dict(cls, data)


@dataclass
class Evidence:
    run_id: str
    task_id: str
    config: str
    run_index: int = 0
    meta: dict[str, Any] = field(default_factory=dict)
    trace: list[dict[str, Any]] = field(default_factory=list)
    final_state: dict[str, Any] = field(default_factory=dict)
    final_reply: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Evidence":
        return _from_dict(cls, data)

    def save(self, path: str) -> None:
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(self.to_dict(), fh, ensure_ascii=False, indent=2)

    @classmethod
    def load(cls, path: str) -> "Evidence":
        with open(path, encoding="utf-8") as fh:
            return cls.from_dict(json.load(fh))


@dataclass
class Assertion:
    id: str
    scope: str                         # "state" | "trace" | "output_struct" | "output_fact"
    expr: Any                          # type-specific expression, see engine
    source: str = "hand"               # hand | generated | mutant
    mandatory: bool = True
    criterion_ref: str = ""            # which failure-type criterion this implements

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Assertion":
        return _from_dict(cls, data)


@dataclass
class Verdict:
    run_id: str
    assertion_id: str
    result: str                        # PASS | FAIL | UNKNOWN | ERROR
    evidence_refs: list[str] = field(default_factory=list)
    detail: str = ""
    scope: str = ""                    # state | trace | output_struct | output_fact | judge

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Verdict":
        return _from_dict(cls, data)


@dataclass
class Label:
    run_id: str
    overall: str | None = None         # "good" | "bad"
    item_results: dict[str, str] = field(default_factory=dict)
    annotator: str = ""
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Label":
        return _from_dict(cls, data)


def read_jsonl(path: str):
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                yield json.loads(line)


def write_jsonl(path: str, records) -> None:
    with open(path, "w", encoding="utf-8") as fh:
        for rec in records:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
