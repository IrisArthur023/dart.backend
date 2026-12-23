"""MCP server directory, user connections, and Google Workspace connector endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.integration import MCPConnection
from app.models.user import User
from app.schemas.integration import (
    AssistantProfileEntry,
    CalendarEventCreate,
    GmailSendRequest,
    MCPConfigExport,
    MCPConnectionCreate,
    MCPConnectionRead,
    MCPConnectionUpdate,
    MCPServerCatalogEntry,
)
from app.services.google_workspace import (
    create_calendar_event,
    get_gmail_message,
    list_calendar_events,
    list_gmail_messages,
    search_drive_files,
    send_gmail_message,
)
from app.services.mcp_catalog import ASSISTANT_PROFILES, MCP_CATALOG, MCP_DIRECTORIES
from app.services.mcp_service import (
    export_mcp_config,
    serialize_mcp_connection,
    update_mcp_connection,
    upsert_mcp_connection,
)

router = APIRouter(prefix="/integrations", tags=["integrations"])


# ── MCP Server Directory & Recommended Stack ────────────────────────────────

@router.get("/mcp/catalog", response_model=list[MCPServerCatalogEntry])
def get_mcp_catalog(
    category: str | None = Query(
        default=None,
        description="Filter by: students, project_managers, developers, communication, ai_research",
    ),
    transport: str | None = Query(default=None, description="Filter by: remote or local"),
    recommended_only: bool = Query(default=False, description="Only return top-15 recommended stack"),
    q: str | None = Query(default=None, description="Search by name, connector, or description"),
):
    items = MCP_CATALOG
    if category:
        items = [i for i in items if i.category == category]
    if transport:
        items = [i for i in items if i.transport == transport]
    if recommended_only:
        items = sorted(
            [i for i in items if i.priority_rank is not None],
            key=lambda x: x.priority_rank or 999,
        )
    if q:
        needle = q.lower().strip()
        items = [
            i
            for i in items
            if needle in i.name.lower()
            or needle in i.description.lower()
            or needle in i.connector.lower()
            or needle in i.key.lower()
        ]
    return items


@router.get("/mcp/directories")
def get_mcp_directories():
    return MCP_DIRECTORIES


@router.get("/mcp/profiles", response_model=list[AssistantProfileEntry])
def get_mcp_assistant_profiles():
    return ASSISTANT_PROFILES


# ── User MCP Connections CRUD + Config Export ─────────────────────────────────

@router.get("/mcp/connections", response_model=list[MCPConnectionRead])
def list_mcp_connections(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conns = (
        db.query(MCPConnection)
        .filter(MCPConnection.user_id == current_user.id)
        .order_by(MCPConnection.created_at.desc())
        .all()
    )
    return [serialize_mcp_connection(c) for c in conns]


@router.post("/mcp/connections", response_model=MCPConnectionRead, status_code=status.HTTP_201_CREATED)
def connect_mcp_server(
    payload: MCPConnectionCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conn = upsert_mcp_connection(db, current_user, payload)
    return serialize_mcp_connection(conn)


@router.patch("/mcp/connections/{connection_id}", response_model=MCPConnectionRead)
def patch_mcp_connection(
    connection_id: str,
    payload: MCPConnectionUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conn = update_mcp_connection(db, current_user, connection_id, payload)
    return serialize_mcp_connection(conn)


@router.delete("/mcp/connections/{connection_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_mcp_connection(
    connection_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conn = (
        db.query(MCPConnection)
        .filter(MCPConnection.id == connection_id, MCPConnection.user_id == current_user.id)
        .first()
    )
    if conn is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="MCP connection not found."
        )
    db.delete(conn)
    db.commit()


@router.get("/mcp/export", response_model=MCPConfigExport)
def export_user_mcp_config(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return export_mcp_config(db, current_user)


# ── Google Calendar Connector ─────────────────────────────────────────────────

@router.get("/google/calendar/events")
async def get_calendar_events(
    calendar_id: str = Query(default="primary"),
    time_min: str | None = Query(default=None),
    time_max: str | None = Query(default=None),
    max_results: int = Query(default=25, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return await list_calendar_events(
        current_user,
        db,
        calendar_id=calendar_id,
        time_min=time_min,
        time_max=time_max,
        max_results=max_results,
    )


@router.post("/google/calendar/events", status_code=status.HTTP_201_CREATED)
async def add_calendar_event(
    payload: CalendarEventCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return await create_calendar_event(
        current_user,
        db,
        summary=payload.summary,
        start_iso=payload.start_iso,
        end_iso=payload.end_iso,
        timezone=payload.timezone,
        description=payload.description,
        location=payload.location,
        calendar_id=payload.calendar_id,
    )


# ── Gmail Connector ───────────────────────────────────────────────────────────

@router.get("/google/gmail/messages")
async def get_gmail_messages(
    q: str | None = Query(default=None, description="Gmail search query"),
    max_results: int = Query(default=20, ge=1, le=50),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return await list_gmail_messages(current_user, db, query=q, max_results=max_results)


@router.get("/google/gmail/messages/{message_id}")
async def get_single_gmail_message(
    message_id: str,
    fmt: str = Query(default="metadata", alias="format"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return await get_gmail_message(current_user, db, message_id=message_id, fmt=fmt)


@router.post("/google/gmail/send")
async def send_email(
    payload: GmailSendRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return await send_gmail_message(
        current_user,
        db,
        to=payload.to,
        subject=payload.subject,
        body=payload.body,
        confirmed=payload.confirmed,
    )


# ── Google Drive Connector ────────────────────────────────────────────────────

@router.get("/google/drive/files")
async def list_drive_files(
    q: str | None = Query(default=None, description="File name search query"),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return await search_drive_files(current_user, db, query=q, page_size=page_size)
