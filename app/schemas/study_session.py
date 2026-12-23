from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class StudySessionBase(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    mode: str = Field(default="pomodoro", max_length=50)
    planned_minutes: int = Field(default=25, ge=1, le=720)
    actual_minutes: int | None = Field(default=None, ge=0, le=1440)
    started_at: datetime | None = None
    ended_at: datetime | None = None
    notes: str | None = None
    focus_rating: int | None = Field(default=None, ge=1, le=5)
    course_id: str | None = None
    task_id: str | None = None
    google_event_id: str | None = None


class StudySessionCreate(StudySessionBase):
    pass


class StudySessionUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    mode: str | None = Field(default=None, max_length=50)
    planned_minutes: int | None = Field(default=None, ge=1, le=720)
    actual_minutes: int | None = Field(default=None, ge=0, le=1440)
    started_at: datetime | None = None
    ended_at: datetime | None = None
    notes: str | None = None
    focus_rating: int | None = Field(default=None, ge=1, le=5)
    course_id: str | None = None
    task_id: str | None = None
    google_event_id: str | None = None


class StudySessionRead(StudySessionBase):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    started_at: datetime
    created_at: datetime
    updated_at: datetime


class StudySessionStats(BaseModel):
    total_sessions: int
    total_minutes: int
    average_focus_rating: float | None = None
