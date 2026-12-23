from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class AIChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=12000)
    conversation_id: str | None = None
    assistant_profile: str = Field(
        default="personal",
        description="One of: research, project_manager, coding, personal, design",
    )
    include_workspace_context: bool = True


class AIMessageRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    conversation_id: str
    role: str
    content: str
    provider: str | None = None
    model: str | None = None
    created_at: datetime


class AIConversationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    assistant_profile: str
    created_at: datetime
    updated_at: datetime


class AIConversationDetail(AIConversationRead):
    messages: list[AIMessageRead] = []


class AIChatResponse(BaseModel):
    conversation_id: str
    assistant_profile: str
    reply: str
    provider: str
    model: str
    active_mcp_servers: list[str] = []


class StudyPlanRequest(BaseModel):
    course_ids: list[str] | None = None
    days_ahead: int = Field(default=7, ge=1, le=60)
    daily_hours: float = Field(default=3.0, ge=0.5, le=16.0)
    goal: str | None = None


class TaskBreakdownRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=300)
    description: str | None = None
    max_subtasks: int = Field(default=6, ge=2, le=15)
