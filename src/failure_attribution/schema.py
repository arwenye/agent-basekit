from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal

Category = Literal[
    "requirement_misunderstanding",
    "process_violation",
    "tool_call_error",
    "verification_hack",
    "incomplete_change",
    "feedback_error",
    "nonfunctional_regression",
    "model_execution_error",
    "premature_stop",
]

EVENT_FIELDS: dict[str, tuple[str, ...]] = {
    "message": ("role", "text"),
    "tool_call": ("call_id", "tool", "args"),
    "tool_result": ("call_id", "tool", "ok"),
    "file_change": ("path",),
    "test_run": ("command", "exit_code"),
    "finish": ("claim",),
}


@dataclass(frozen=True)
class Event:
    step: int
    kind: str
    data: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.kind not in EVENT_FIELDS:
            raise ValueError(f"unknown event kind: {self.kind!r}")
        missing = [name for name in EVENT_FIELDS[self.kind] if name not in self.data]
        if missing:
            raise ValueError(f"{self.kind} event missing fields: {missing}")


@dataclass(frozen=True)
class TaskSpec:
    task_id: str = "unknown"
    required_artifacts: tuple[str, ...] = ()
    required_commands: tuple[str, ...] = ()
    protected_paths: tuple[str, ...] = ()


@dataclass(frozen=True)
class Trace:
    trace_id: str
    events: tuple[Event, ...]
    outcome: str = "failed"
    task: TaskSpec = field(default_factory=TaskSpec)

    def of_kind(self, kind: str) -> list[Event]:
        return [event for event in self.events if event.kind == kind]

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "Trace":
        task_data = dict(raw.get("task") or {})
        for name in ("required_artifacts", "required_commands", "protected_paths"):
            if name in task_data:
                task_data[name] = tuple(task_data[name])
        events = tuple(
            Event(item["step"], item["kind"], item.get("data", {}))
            for item in raw["events"]
        )
        return cls(
            trace_id=raw["trace_id"],
            events=events,
            outcome=raw.get("outcome", "failed"),
            task=TaskSpec(**task_data),
        )


@dataclass(frozen=True)
class Evidence:
    step: int
    detail: str


@dataclass(frozen=True)
class Finding:
    rule_id: str
    category: Category
    step: int
    summary: str
    evidence: tuple[Evidence, ...]
    confidence: float


ReportStatus = Literal["localized", "candidate", "not_attributed"]


@dataclass(frozen=True)
class Report:
    trace_id: str
    task_id: str
    outcome: str
    status: ReportStatus
    first_error: Finding | None
    findings: tuple[Finding, ...]
    rules_run: tuple[str, ...]
    requires_adjudication: bool

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
