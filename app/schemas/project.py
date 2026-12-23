from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.project import ProjectStatus


class ProjectBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    description: str | None = None
    color: str = Field(default="#6366F1", max_length=20)
    status: ProjectStatus = ProjectStatus.ACTIVE
    due_date: datetime | None = None
    external_ref: str | None = Field(default=None, max_length=255)


class ProjectCreate(ProjectBase):
    pass


class ProjectUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = None
    color: str | None = Field(default=None, max_length=20)
    status: ProjectStatus | None = None
    due_date: datetime | None = None
    external_ref: str | None = Field(default=None, max_length=255)


class ProjectRead(ProjectBase):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    created_at: datetime
    updated_at: datetime
