"""Google Workspace API client (Calendar, Gmail, Drive) using stored OAuth tokens."""

import base64
from email.message import EmailMessage
from typing import Any

import httpx
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.user import User
from app.services.auth_service import get_valid_google_access_token

CALENDAR_BASE = "https://www.googleapis.com/calendar/v3"
GMAIL_BASE = "https://gmail.googleapis.com/gmail/v1"
DRIVE_BASE = "https://www.googleapis.com/drive/v3"


async def _google_request(
    user: User,
    db: Session,
    method: str,
    url: str,
    *,
    params: dict[str, Any] | None = None,
    json_body: dict[str, Any] | None = None,
) -> dict[str, Any]:
    token = await get_valid_google_access_token(user, db)
    async with httpx.AsyncClient(timeout=20.0) as client:
        response = await client.request(
            method,
            url,
            headers={"Authorization": f"Bearer {token}"},
            params=params,
            json=json_body,
        )
    if response.status_code >= 400:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Google API error ({response.status_code}): {response.text[:500]}",
        )
    if not response.content:
        return {}
    return response.json()


# ── Google Calendar ───────────────────────────────────────────────────────────

async def list_calendar_events(
    user: User,
    db: Session,
    *,
    calendar_id: str = "primary",
    time_min: str | None = None,
    time_max: str | None = None,
    max_results: int = 25,
) -> dict[str, Any]:
    params: dict[str, Any] = {
        "singleEvents": "true",
        "orderBy": "startTime",
        "maxResults": max_results,
    }
    if time_min:
        params["timeMin"] = time_min
    if time_max:
        params["timeMax"] = time_max
    return await _google_request(
        user, db, "GET", f"{CALENDAR_BASE}/calendars/{calendar_id}/events", params=params
    )


async def create_calendar_event(
    user: User,
    db: Session,
    *,
    summary: str,
    start_iso: str,
    end_iso: str,
    timezone: str = "UTC",
    description: str | None = None,
    location: str | None = None,
    calendar_id: str = "primary",
) -> dict[str, Any]:
    body: dict[str, Any] = {
        "summary": summary,
        "start": {"dateTime": start_iso, "timeZone": timezone},
        "end": {"dateTime": end_iso, "timeZone": timezone},
    }
    if description:
        body["description"] = description
    if location:
        body["location"] = location
    return await _google_request(
        user, db, "POST", f"{CALENDAR_BASE}/calendars/{calendar_id}/events", json_body=body
    )


# ── Gmail ─────────────────────────────────────────────────────────────────────

async def list_gmail_messages(
    user: User,
    db: Session,
    *,
    query: str | None = None,
    max_results: int = 20,
) -> dict[str, Any]:
    params: dict[str, Any] = {"maxResults": max_results}
    if query:
        params["q"] = query
    return await _google_request(
        user, db, "GET", f"{GMAIL_BASE}/users/me/messages", params=params
    )


async def get_gmail_message(
    user: User,
    db: Session,
    *,
    message_id: str,
    fmt: str = "metadata",
) -> dict[str, Any]:
    return await _google_request(
        user,
        db,
        "GET",
        f"{GMAIL_BASE}/users/me/messages/{message_id}",
        params={"format": fmt},
    )


async def send_gmail_message(
    user: User,
    db: Session,
    *,
    to: str,
    subject: str,
    body: str,
    confirmed: bool,
) -> dict[str, Any]:
    if not confirmed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Explicit confirmation (confirmed=true) is required before sending an email.",
        )

    msg = EmailMessage()
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)
    raw = base64.urlsafe_b64encode(msg.as_bytes()).decode("utf-8")

    return await _google_request(
        user,
        db,
        "POST",
        f"{GMAIL_BASE}/users/me/messages/send",
        json_body={"raw": raw},
    )


# ── Google Drive ──────────────────────────────────────────────────────────────

async def search_drive_files(
    user: User,
    db: Session,
    *,
    query: str | None = None,
    page_size: int = 20,
) -> dict[str, Any]:
    params: dict[str, Any] = {
        "pageSize": page_size,
        "fields": "files(id,name,mimeType,modifiedTime,webViewLink,size)",
    }
    if query:
        safe_q = query.replace("'", "\\'")
        params["q"] = f"name contains '{safe_q}' and trashed = false"
    else:
        params["q"] = "trashed = false"
    return await _google_request(user, db, "GET", f"{DRIVE_BASE}/files", params=params)
