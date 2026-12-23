from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.reminder import ReminderChannel


class ReminderBase(BaseModel):
    title: str = Field(..., min_length=1, max_length=250)
    message: str | None = None
    remind_at: datetime
    channel: ReminderChannel = ReminderChannel.IN_APP
    task_id: str | None = None
    google_event_id: str | None = None


class ReminderCreate(ReminderBase):
    pass


class ReminderUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=250)
    message: str | None = None
    remind_at: datetime | None = None
    channel: ReminderChannel | None = None
    is_dismissed: bool | None = None
    task_id: str | None = None
    google_event_id: str | None = None


class ReminderRead(ReminderBase):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    is_sent: bool
    sent_at: datetime | None = None
    is_dismissed: bool
    created_at: datetime
    updated_at: datetime
