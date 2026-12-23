"""Google OAuth 2.0 authentication service with automatic Calendar, Gmail & Drive scopes."""

from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import urlencode

import httpx
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import (
    create_access_token,
    create_oauth_state,
    create_refresh_token,
    decrypt_secret,
    encrypt_secret,
)
from app.models.user import OAuthAccount, User
from app.schemas.auth import GoogleConnectionStatus, TokenResponse, UserRead

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URL = "https://www.googleapis.com/oauth2/v3/userinfo"


def build_google_connection_status(oauth_account: OAuthAccount | None) -> GoogleConnectionStatus:
    if oauth_account is None:
        return GoogleConnectionStatus(connected=False)
    scopes = oauth_account.scope_list
    return GoogleConnectionStatus(
        connected=True,
        provider=oauth_account.provider,
        calendar_enabled=oauth_account.calendar_enabled,
        gmail_enabled=oauth_account.gmail_enabled,
        drive_enabled=oauth_account.drive_enabled,
        scopes=scopes,
        expires_at=oauth_account.expires_at,
        has_refresh_token=bool(oauth_account.encrypted_refresh_token),
    )


def serialize_user(user: User, db: Session) -> UserRead:
    oauth_account = (
        db.query(OAuthAccount)
        .filter(OAuthAccount.user_id == user.id, OAuthAccount.provider == "google")
        .first()
    )
    user_data = UserRead.model_validate(user)
    user_data.google_connection = build_google_connection_status(oauth_account)
    return user_data


def build_google_login_url(redirect_after: str | None = None) -> tuple[str, str, list[str]]:
    if not settings.google_oauth_configured:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Google OAuth is not configured. Set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET.",
        )

    state = create_oauth_state(redirect_after=redirect_after)
    params = {
        "client_id": settings.google_client_id,
        "redirect_uri": settings.google_redirect_uri,
        "response_type": "code",
        "scope": " ".join(settings.google_scopes),
        "access_type": "offline",
        "include_granted_scopes": "true",
        "prompt": "consent",
        "state": state,
    }
    return f"{GOOGLE_AUTH_URL}?{urlencode(params)}", state, settings.google_scopes


async def exchange_code_for_google_tokens(code: str, redirect_uri: str | None = None) -> dict[str, Any]:
    if not settings.google_oauth_configured:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Google OAuth is not configured. Set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET.",
        )

    async with httpx.AsyncClient(timeout=20.0) as client:
        response = await client.post(
            GOOGLE_TOKEN_URL,
            data={
                "code": code,
                "client_id": settings.google_client_id,
                "client_secret": settings.google_client_secret,
                "redirect_uri": redirect_uri or settings.google_redirect_uri,
                "grant_type": "authorization_code",
            },
        )
    if response.status_code != 200:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Google token exchange failed: {response.text}",
        )
    return response.json()


async def fetch_google_userinfo(access_token: str) -> dict[str, Any]:
    async with httpx.AsyncClient(timeout=15.0) as client:
        response = await client.get(
            GOOGLE_USERINFO_URL,
            headers={"Authorization": f"Bearer {access_token}"},
        )
    if response.status_code != 200:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Failed to fetch Google user profile.",
        )
    return response.json()


def verify_google_id_token_payload(raw_id_token: str) -> dict[str, Any]:
    """Verify a Google ID token using google-auth."""
    from google.auth.transport import requests as google_requests
    from google.oauth2 import id_token as google_id_token

    if not settings.google_client_id:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="GOOGLE_CLIENT_ID must be configured to verify ID tokens.",
        )
    try:
        return google_id_token.verify_oauth2_token(
            raw_id_token,
            google_requests.Request(),
            settings.google_client_id,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid Google ID token: {exc}",
        ) from exc


def upsert_google_user(
    db: Session,
    *,
    google_sub: str,
    email: str,
    full_name: str | None = None,
    avatar_url: str | None = None,
    access_token: str | None = None,
    refresh_token: str | None = None,
    scopes: str = "",
    expires_in: int | None = None,
) -> User:
    user = db.query(User).filter((User.google_sub == google_sub) | (User.email == email)).first()
    if user is None:
        user = User(
            email=email,
            google_sub=google_sub,
            full_name=full_name,
            avatar_url=avatar_url,
        )
        db.add(user)
        db.flush()
    else:
        user.google_sub = google_sub
        if full_name:
            user.full_name = full_name
        if avatar_url:
            user.avatar_url = avatar_url

    if access_token or refresh_token or scopes:
        oauth_account = (
            db.query(OAuthAccount)
            .filter(OAuthAccount.user_id == user.id, OAuthAccount.provider == "google")
            .first()
        )
        expires_at = (
            datetime.now(timezone.utc) + timedelta(seconds=expires_in)
            if expires_in
            else None
        )
        scope_set = set(scopes.split(" ")) if scopes else set()
        calendar_enabled = any("calendar" in s for s in scope_set) if scope_set else True
        gmail_enabled = any("gmail" in s for s in scope_set) if scope_set else True
        drive_enabled = any("drive" in s for s in scope_set) if scope_set else False

        if oauth_account is None:
            oauth_account = OAuthAccount(
                user_id=user.id,
                provider="google",
                provider_account_id=google_sub,
                encrypted_access_token=encrypt_secret(access_token),
                encrypted_refresh_token=encrypt_secret(refresh_token),
                scopes=scopes,
                expires_at=expires_at,
                calendar_enabled=calendar_enabled,
                gmail_enabled=gmail_enabled,
                drive_enabled=drive_enabled,
            )
            db.add(oauth_account)
        else:
            oauth_account.provider_account_id = google_sub
            if access_token:
                oauth_account.encrypted_access_token = encrypt_secret(access_token)
            if refresh_token:
                oauth_account.encrypted_refresh_token = encrypt_secret(refresh_token)
            if scopes:
                oauth_account.scopes = scopes
                oauth_account.calendar_enabled = calendar_enabled
                oauth_account.gmail_enabled = gmail_enabled
                oauth_account.drive_enabled = drive_enabled
            if expires_at:
                oauth_account.expires_at = expires_at

    db.commit()
    db.refresh(user)
    return user


def issue_token_response(user: User, db: Session) -> TokenResponse:
    access = create_access_token(user.id, extra_claims={"email": user.email})
    refresh = create_refresh_token(user.id)
    return TokenResponse(
        access_token=access,
        refresh_token=refresh,
        expires_in=settings.access_token_expire_minutes * 60,
        user=serialize_user(user, db),
    )


async def get_valid_google_access_token(user: User, db: Session) -> str:
    """Return a valid Google access token, refreshing automatically when expired."""
    oauth_account = (
        db.query(OAuthAccount)
        .filter(OAuthAccount.user_id == user.id, OAuthAccount.provider == "google")
        .first()
    )
    if oauth_account is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Google account is not connected for this user. Sign in with Google first.",
        )

    now = datetime.now(timezone.utc)
    expires_at = oauth_account.expires_at
    if expires_at and expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)

    access_token = decrypt_secret(oauth_account.encrypted_access_token)
    if access_token and (expires_at is None or expires_at > now + timedelta(seconds=60)):
        return access_token

    refresh_token = decrypt_secret(oauth_account.encrypted_refresh_token)
    if not refresh_token or not settings.google_oauth_configured:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Google access token expired and cannot be refreshed. Please sign in again.",
        )

    async with httpx.AsyncClient(timeout=20.0) as client:
        response = await client.post(
            GOOGLE_TOKEN_URL,
            data={
                "client_id": settings.google_client_id,
                "client_secret": settings.google_client_secret,
                "refresh_token": refresh_token,
                "grant_type": "refresh_token",
            },
        )
    if response.status_code != 200:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Failed to refresh Google access token. Please sign in again.",
        )

    data = response.json()
    new_access = data["access_token"]
    expires_in = int(data.get("expires_in", 3600))
    oauth_account.encrypted_access_token = encrypt_secret(new_access)
    oauth_account.expires_at = now + timedelta(seconds=expires_in)
    if data.get("scope"):
        oauth_account.scopes = data["scope"]
    db.commit()
    return new_access
