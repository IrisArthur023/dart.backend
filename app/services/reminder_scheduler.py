"""Background reminder scheduler using APScheduler (gracefully optional)."""

import logging
from datetime import datetime, timezone

from app.core.database import SessionLocal
from app.models.reminder import Reminder

logger = logging.getLogger(__name__)
_scheduler = None


def process_due_reminders() -> int:
    """Mark due, unsent, non-dismissed reminders as sent."""
    now = datetime.now(timezone.utc)
    db = SessionLocal()
    try:
        due = (
            db.query(Reminder)
            .filter(
                Reminder.is_sent.is_(False),
                Reminder.is_dismissed.is_(False),
                Reminder.remind_at <= now,
            )
            .all()
        )
        for reminder in due:
            reminder.is_sent = True
            reminder.sent_at = now
        if due:
            db.commit()
            logger.info("Processed %d due reminder(s).", len(due))
        return len(due)
    finally:
        db.close()


def start_scheduler() -> None:
    global _scheduler
    if _scheduler is not None:
        return
    try:
        from apscheduler.schedulers.background import BackgroundScheduler
    except ImportError:
        logger.warning("APScheduler not installed; reminder background scheduler disabled.")
        return

    _scheduler = BackgroundScheduler()
    _scheduler.add_job(process_due_reminders, "interval", seconds=60, id="dart_due_reminders")
    _scheduler.start()
    logger.info("Started reminder background scheduler.")


def stop_scheduler() -> None:
    global _scheduler
    if _scheduler is not None:
        _scheduler.shutdown(wait=False)
        _scheduler = None
