"""Explicit, serialisable state for the Data Collection Agent.

The whole agent can be stopped while it waits for a person, saved as JSON and
resumed later (another request, another process) from this state alone.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal
import uuid

from pydantic import BaseModel, Field

from ingestion.normalize import Candidate


FieldStatus = Literal[
    "missing",             # no candidate found
    "conflict",            # candidates disagree
    "needs_confirmation",  # one value, but uncertain (unit, derived, memory, suspicious)
    "proposed",            # one clear value, waiting for final approval
    "approved",            # a person approved it
    "skipped",             # optional field the person chose not to provide
]

QuestionKind = Literal[
    "provide_value", "resolve_conflict", "confirm_value", "select_entity", "approve",
]

AgentStatus = Literal["running", "awaiting_user", "completed", "failed", "stopped_max_steps"]


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class FieldState(BaseModel):
    field: str
    required: bool
    ask_if_missing: bool = False   # optional but useful: ask once, person may skip
    candidates: list[Candidate] = Field(default_factory=list)
    selected: Candidate | None = None
    status: FieldStatus = "missing"
    reasons: list[str] = Field(default_factory=list)  # why it is not simply "proposed"
    memory_checked: bool = False
    asked: bool = False
    locked: bool = False           # a person chose this value; automatic reconciliation keeps it


class Question(BaseModel):
    id: str = Field(default_factory=lambda: uuid.uuid4().hex[:8])
    kind: QuestionKind
    field: str | None = None
    prompt: str
    reason: str
    options: list[dict[str, Any]] = Field(default_factory=list)
    allow_skip: bool = False


class Step(BaseModel):
    """One turn of the decision cycle, kept as an audit trail."""

    n: int
    thought: str
    action: str
    args: dict[str, Any] = Field(default_factory=dict)
    observation: str = ""
    at: str = Field(default_factory=now)


class FileStatus(BaseModel):
    path: str
    name: str
    status: Literal["pending", "read", "failed"] = "pending"
    kind: str | None = None
    blocks: int = 0
    messages: list[str] = Field(default_factory=list)


class AgentState(BaseModel):
    task_id: str = Field(default_factory=lambda: uuid.uuid4().hex[:12])
    task: str = "Collect and approve factory data for a CBAM emissions calculation"
    factory_id: str
    period: str
    include_indirect: bool = False
    files: list[FileStatus] = Field(default_factory=list)
    fields: dict[str, FieldState] = Field(default_factory=dict)
    ambiguous_tables: list[dict[str, Any]] = Field(default_factory=list)
    process_routes: dict[str, list[str]] = Field(default_factory=dict)
    open_questions: list[Question] = Field(default_factory=list)
    answered: list[dict[str, Any]] = Field(default_factory=list)
    engine_issues: list[dict[str, str]] = Field(default_factory=list)
    engine_status: Literal["not_checked", "unavailable", "ok", "issues"] = "not_checked"
    dirty: bool = True                       # fields changed since last check
    plausibility_checked: bool = False
    approval: dict[str, Any] | None = None   # who approved, when
    status: AgentStatus = "running"
    trace: list[Step] = Field(default_factory=list)
    result: dict[str, Any] | None = None

    def unresolved(self) -> list[FieldState]:
        return [f for f in self.fields.values() if f.status in ("missing", "conflict", "needs_confirmation")
                and (f.required or f.candidates or (f.ask_if_missing and not f.asked))]
