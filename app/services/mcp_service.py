"""Service for managing per-user MCP server connections and config export."""

import json
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.security import encrypt_secret
from app.models.integration import MCPConnection
from app.models.user import User
from app.schemas.integration import (
    MCPConfigExport,
    MCPConnectionCreate,
    MCPConnectionRead,
    MCPConnectionUpdate,
)
from app.services.mcp_catalog import MCP_CATALOG_BY_KEY


def serialize_mcp_connection(conn: MCPConnection) -> MCPConnectionRead:
    args: list[str] = []
    if conn.args_json:
        try:
            args = json.loads(conn.args_json)
        except json.JSONDecodeError:
            args = []
    return MCPConnectionRead(
        id=conn.id,
        server_key=conn.server_key,
        display_name=conn.display_name,
        category=conn.category,
        transport=conn.transport,
        endpoint_url=conn.endpoint_url,
        command=conn.command,
        args=args,
        has_credentials=bool(conn.encrypted_credentials),
        enabled=conn.enabled,
        read_only=conn.read_only,
        requires_confirmation=conn.requires_confirmation,
        status=conn.status,
        created_at=conn.created_at,
        updated_at=conn.updated_at,
    )


def upsert_mcp_connection(
    db: Session, user: User, payload: MCPConnectionCreate
) -> MCPConnection:
    catalog_entry = MCP_CATALOG_BY_KEY.get(payload.server_key)
    if catalog_entry is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Unknown MCP server key: '{payload.server_key}'. Check /integrations/mcp/catalog.",
        )

    existing = (
        db.query(MCPConnection)
        .filter(
            MCPConnection.user_id == user.id,
            MCPConnection.server_key == payload.server_key,
        )
        .first()
    )

    endpoint_url = payload.endpoint_url or catalog_entry.endpoint_url
    command = payload.command or catalog_entry.local_command
    args = payload.args if payload.args is not None else catalog_entry.local_args
    args_json = json.dumps(args) if args else None

    if existing is None:
        existing = MCPConnection(
            user_id=user.id,
            server_key=catalog_entry.key,
            display_name=catalog_entry.name,
            category=catalog_entry.category,
            transport=catalog_entry.transport,
            endpoint_url=endpoint_url,
            command=command,
            args_json=args_json,
            encrypted_credentials=encrypt_secret(payload.credentials),
            enabled=payload.enabled,
            read_only=payload.read_only,
            requires_confirmation=payload.requires_confirmation,
            status="connected" if catalog_entry.auth_type == "none" else "configured",
        )
        db.add(existing)
    else:
        existing.endpoint_url = endpoint_url
        existing.command = command
        existing.args_json = args_json
        if payload.credentials is not None:
            existing.encrypted_credentials = encrypt_secret(payload.credentials)
        existing.enabled = payload.enabled
        existing.read_only = payload.read_only
        existing.requires_confirmation = payload.requires_confirmation

    db.commit()
    db.refresh(existing)
    return existing


def update_mcp_connection(
    db: Session, user: User, connection_id: str, payload: MCPConnectionUpdate
) -> MCPConnection:
    conn = (
        db.query(MCPConnection)
        .filter(MCPConnection.id == connection_id, MCPConnection.user_id == user.id)
        .first()
    )
    if conn is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="MCP connection not found."
        )

    if payload.endpoint_url is not None:
        conn.endpoint_url = payload.endpoint_url
    if payload.command is not None:
        conn.command = payload.command
    if payload.args is not None:
        conn.args_json = json.dumps(payload.args)
    if payload.credentials is not None:
        conn.encrypted_credentials = encrypt_secret(payload.credentials)
    if payload.enabled is not None:
        conn.enabled = payload.enabled
    if payload.read_only is not None:
        conn.read_only = payload.read_only
    if payload.requires_confirmation is not None:
        conn.requires_confirmation = payload.requires_confirmation

    db.commit()
    db.refresh(conn)
    return conn


def export_mcp_config(db: Session, user: User) -> MCPConfigExport:
    """Export enabled MCP connections in the standard `mcpServers` JSON format."""
    connections = (
        db.query(MCPConnection)
        .filter(MCPConnection.user_id == user.id, MCPConnection.enabled.is_(True))
        .all()
    )
    servers: dict[str, dict[str, Any]] = {}
    for conn in connections:
        if conn.transport == "remote" and conn.endpoint_url:
            servers[conn.server_key] = {"url": conn.endpoint_url}
        elif conn.transport == "local" and conn.command:
            args = json.loads(conn.args_json) if conn.args_json else []
            servers[conn.server_key] = {"command": conn.command, "args": args}
    return MCPConfigExport(mcpServers=servers)
