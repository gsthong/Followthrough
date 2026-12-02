"""Strict HTTP and model-facing mutation contracts."""

from datetime import date, datetime
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field, field_validator

Operation = Literal[
    "CREATE",
    "PATCH",
    "LINK_EVIDENCE",
    "COMPLETE",
    "REOPEN",
    "CANCEL",
    "PROPOSE_DEPENDENCY",
    "ASK_CLARIFICATION",
    "NO_OP",
]
Status = Literal["open", "in_progress", "blocked", "done", "cancelled"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class TaskCreate(Strict):
    project_id: str
    title: str = Field(min_length=1, max_length=300)
    description: str = Field(default="", max_length=10000)
    owner_id: str | None = None
    due_date: date | None = None

    @field_validator("title")
    @classmethod
    def nonblank(cls, value):
        if not value.strip():
            raise ValueError("blank")
        return value.strip()


class TaskPatch(Strict):
    title: str | None = Field(default=None, min_length=1, max_length=300)
    description: str | None = Field(default=None, max_length=10000)
    owner_id: str | None = None
    due_date: date | None = None
    status: Status | None = None


class MutationInput(Strict):
    expected_version: int = Field(ge=1)
    patch: TaskPatch


class VersionInput(Strict):
    expected_version: int = Field(ge=1)


class IngestInput(Strict):
    project_id: str
    text: str = Field(min_length=1, max_length=80000)
    occurred_at: datetime
    timezone: str = "Asia/Ho_Chi_Minh"
    actor_id: str | None = None
    source_type: Literal["manual", "meeting"] = "manual"
    consent_to_process: bool
    fixture_mode: bool = False
    external_event_id: str | None = Field(default=None, min_length=1, max_length=200)

    @field_validator("occurred_at")
    @classmethod
    def aware(cls, value):
        if value.tzinfo is None:
            raise ValueError("timezone required")
        return value

    @field_validator("timezone")
    @classmethod
    def zone(cls, value):
        try:
            ZoneInfo(value)
        except (KeyError, ValueError):
            raise ValueError("unknown timezone") from None
        return value


class AcceptInput(Strict):
    patch: TaskPatch | None = None


class SwitchPersonInput(Strict):
    person_id: str = Field(min_length=1, max_length=36)


class SettingsInput(Strict):
    automation_policy: Literal["observe", "balanced", "proactive"]


class PersonCreate(Strict):
    display_name: str = Field(min_length=1, max_length=120)
    aliases: list[str] = Field(default_factory=list, max_length=10)
    role: Literal["admin", "member"] = "member"

    @field_validator("display_name")
    @classmethod
    def clean_display_name(cls, value):
        if not value.strip():
            raise ValueError("blank")
        return value.strip()


class ProjectCreate(Strict):
    name: str = Field(min_length=1, max_length=160)

    @field_validator("name")
    @classmethod
    def clean_project_name(cls, value):
        if not value.strip():
            raise ValueError("blank")
        return value.strip()


class GroundedQuote(Strict):
    source_event_id: str
    quote: str = Field(min_length=1, max_length=20000)
    start: int = Field(ge=0)
    end: int = Field(ge=1)


class Candidate(Strict):
    operation: Operation
    title: str = Field(min_length=1, max_length=300)
    target_task_id: str | None = None
    owner_ref: str | None = None
    deadline_raw: str | None = Field(default=None, max_length=200)
    patch: TaskPatch = Field(default_factory=TaskPatch)
    evidence: list[GroundedQuote] = Field(min_length=1, max_length=5)
    uncertainties: list[str] = Field(default_factory=list, max_length=10)
    acceptance_state: Literal["explicit", "proposed", "unknown"] = "unknown"
    dependency_task_id: str | None = None


class DecisionItem(Strict):
    statement: str = Field(min_length=1, max_length=1000)
    quote: str = Field(min_length=1, max_length=20000)
    start: int = Field(ge=0)
    end: int = Field(ge=1)


class Extraction(Strict):
    items: list[Candidate] = Field(max_length=20)
    decisions: list[DecisionItem] = Field(default_factory=list, max_length=10)
    ignored: int = Field(default=0, ge=0)

    @field_validator("decisions", mode="before")
    @classmethod
    def coerce_decisions(cls, value):
        if not isinstance(value, list):
            return value
        coerced = []
        for item in value:
            if isinstance(item, str):
                trimmed = item.strip()
                coerced.append(
                    {
                        "statement": trimmed[:1000] if trimmed else item,
                        "quote": trimmed[:20000] if trimmed else item,
                        "start": 0,
                        "end": max(1, len(trimmed)),
                    }
                )
            else:
                coerced.append(item)
        return coerced
