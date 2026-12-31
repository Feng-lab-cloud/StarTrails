"""FastAPI 请求体模型（pydantic）。"""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field


class GradeCreate(BaseModel):
    subject: str
    exam_name: str = ""
    exam_date: str
    score: Optional[float] = None
    full_score: Optional[float] = 100
    status: Literal["normal", "absent"] = "normal"
    tags: list[str] = Field(default_factory=list)
    note: str = ""


class GradeUpdate(BaseModel):
    subject: Optional[str] = None
    exam_name: Optional[str] = None
    exam_date: Optional[str] = None
    score: Optional[float] = None
    full_score: Optional[float] = None
    status: Optional[Literal["normal", "absent"]] = None
    tags: Optional[list[str]] = None
    note: Optional[str] = None


class GoalIn(BaseModel):
    subject: str
    term: str
    target_rate: float


class EventCreate(BaseModel):
    title: str
    date: str
    kind: Literal["event", "task"] = "event"
    start_time: Optional[str] = None
    end_time: Optional[str] = None
    planned_minutes: Optional[int] = None
    subject: str = ""
    tags: list[str] = Field(default_factory=list)
    note: str = ""
    attendee_ids: list[str] = Field(default_factory=list)
    grade_id: Optional[str] = None
    material_ids: list[str] = Field(default_factory=list)


class EventUpdate(BaseModel):
    title: Optional[str] = None
    date: Optional[str] = None
    kind: Optional[Literal["event", "task"]] = None
    start_time: Optional[str] = None
    end_time: Optional[str] = None
    planned_minutes: Optional[int] = None
    subject: Optional[str] = None
    tags: Optional[list[str]] = None
    note: Optional[str] = None
    attendee_ids: Optional[list[str]] = None
    grade_id: Optional[str] = None
    material_ids: Optional[list[str]] = None
    status: Optional[str] = None
    actual_minutes: Optional[int] = None


class EventComplete(BaseModel):
    actual_minutes: int
    note: Optional[str] = None


class EventReschedule(BaseModel):
    date: str
    start_time: Optional[str] = None
    end_time: Optional[str] = None
    planned_minutes: Optional[int] = None


class PersonCreate(BaseModel):
    name: str
    relation: str = ""
    relations: list[str] = Field(default_factory=list)
    next_follow_up: Optional[str] = None
    contact: str = ""
    private_note: str = ""
    tags: list[str] = Field(default_factory=list)


class PersonUpdate(BaseModel):
    name: Optional[str] = None
    relation: Optional[str] = None
    relations: Optional[list[str]] = None
    next_follow_up: Optional[str] = None
    contact: Optional[str] = None
    private_note: Optional[str] = None
    tags: Optional[list[str]] = None


class LinkCreate(BaseModel):
    a_id: str
    b_id: str
    kind: str = "peer"
    label: str = ""


class SettingsPatch(BaseModel):
    timezone: Optional[str] = None
    reduce_motion: Optional[bool] = None
    test_clock: Optional[str] = None


class ImportPreviewIn(BaseModel):
    csv: str


class ImportCommitIn(BaseModel):
    batch_id: str
    lines: list[int] = Field(default_factory=list)


class RestoreIn(BaseModel):
    payload: dict
    mode: Literal['replace'] = 'replace'
    force: bool = False


class ResetIn(BaseModel):
    confirm: bool = False
    scope: Literal["all", "real", "sample"] = "all"
