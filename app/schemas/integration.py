from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class MCPServerCatalogEntry(BaseModel):
    key: str
    name: str
    category: str
    subcategory: str | None = None
    description: str
    connector: str
    transport: str  # remote | local
    endpoint_url: str | None = None
    docs_url: str | None = None
    repo_url: str | None = None
    local_command: str | None = None
    local_args: list[str] = []
    auth_type: str = "oauth"  # oauth | api_key | google_sso | none | local
    priority_rank: int | None = None
    recommended_read_only: bool = True
    requires_confirmation_for_writes: bool = True


class AssistantProfileEntry(BaseModel):
    key: str
    name: str
    description: str
    recommended_mcp_keys: list[str]


class MCPConnectionCreate(BaseModel):
    server_key: str = Field(..., min_length=1, max_length=100)
    endpoint_url: str | None = Field(default=None, max_length=1024)
    command: str | None = Field(default=None, max_length=200)
    args: list[str] | None = None
    credentials: str | None = None  # Stored encrypted at rest, never returned
    enabled: bool = True
    read_only: bool = True
    requires_confirmation: bool = True


class MCPConnectionUpdate(BaseModel):
    endpoint_url: str | None = Field(default=None, max_length=1024)
    command: str | None = Field(default=None, max_length=200)
    args: list[str] | None = None
    credentials: str | None = None
    enabled: bool | None = None
    read_only: bool | None = None
    requires_confirmation: bool | None = None


class MCPConnectionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    server_key: str
    display_name: str
    category: str
    transport: str
    endpoint_url: str | None = None
    command: str | None = None
    args: list[str] = []
    has_credentials: bool = False
    enabled: bool
    read_only: bool
    requires_confirmation: bool
    status: str
    created_at: datetime
    updated_at: datetime


class MCPConfigExport(BaseModel):
    mcpServers: dict[str, dict[str, Any]]


class CalendarEventCreate(BaseModel):
    summary: str = Field(..., min_length=1, max_length=250)
    description: str | None = None
    location: str | None = None
    start_iso: str
    end_iso: str
    timezone: str = "UTC"
    calendar_id: str = "primary"


class GmailSendRequest(BaseModel):
    to: str = Field(..., min_length=3, max_length=320)
    subject: str = Field(..., min_length=1, max_length=300)
    body: str = Field(..., min_length=1)
    confirmed: bool = Field(
        default=False,
        description="Explicit user confirmation required before sending emails.",
    )
