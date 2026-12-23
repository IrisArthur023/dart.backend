from datetime import datetime, timezone
import uuid

from sqlalchemy import DateTime, String


def generate_uuid() -> str:
    return str(uuid.uuid4())


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class TimestampMixin:
    created_at = DateTime(timezone=True)
    updated_at = DateTime(timezone=True)


IDType = String(36)
