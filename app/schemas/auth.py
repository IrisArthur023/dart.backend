from datetime import datetime

from pydantic import BaseModel, ConfigDict


class GoogleConnectionStatus(BaseModel):
    connected: bool
    provider: str = "google"
    calendar_enabled: bool = False
    gmail_enabled: bool = False
    drive_enabled: bool = False
    scopes: list[str] = []
    expires_at: datetime | None = None
    has_refresh_token: bool = False


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    email: str
    full_name: str | None = None
    avatar_url: str | None = None
    role: str
    timezone: str
    is_active: bool
    created_at: datetime
    google_connection: GoogleConnectionStatus | None = None


class UserUpdate(BaseModel):
    full_name: str | None = None
    role: str | None = None
    timezone: str | None = None


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserRead


class RefreshTokenRequest(BaseModel):
    refresh_token: str


class GoogleTokenExchangeRequest(BaseModel):
    """Exchange a Google OAuth authorization code or verified ID token from the SPA."""

    code: str | None = None
    redirect_uri: str | None = None
    id_token: str | None = None


class GoogleLoginURLResponse(BaseModel):
    authorization_url: str
    state: str
    scopes: list[str]
