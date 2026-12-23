from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class CourseBase(BaseModel):
    code: str | None = Field(default=None, max_length=50)
    title: str = Field(..., min_length=1, max_length=200)
    instructor: str | None = Field(default=None, max_length=200)
    term: str | None = Field(default=None, max_length=100)
    description: str | None = None
    color: str = Field(default="#0EA5E9", max_length=20)
    credits: int | None = Field(default=None, ge=0, le=30)
    exam_date: datetime | None = None
    calendar_id: str | None = Field(default=None, max_length=255)


class CourseCreate(CourseBase):
    pass


class CourseUpdate(BaseModel):
    code: str | None = Field(default=None, max_length=50)
    title: str | None = Field(default=None, min_length=1, max_length=200)
    instructor: str | None = Field(default=None, max_length=200)
    term: str | None = Field(default=None, max_length=100)
    description: str | None = None
    color: str | None = Field(default=None, max_length=20)
    credits: int | None = Field(default=None, ge=0, le=30)
    exam_date: datetime | None = None
    calendar_id: str | None = Field(default=None, max_length=255)


class CourseRead(CourseBase):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    created_at: datetime
    updated_at: datetime
