from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.security import decode_token, get_current_user, verify_oauth_state
from app.models.user import OAuthAccount, User
from app.schemas.auth import (
    GoogleConnectionStatus,
    GoogleLoginURLResponse,
    GoogleTokenExchangeRequest,
    RefreshTokenRequest,
    TokenResponse,
    UserRead,
    UserUpdate,
)
from app.services.auth_service import (
    build_google_connection_status,
    build_google_login_url,
    exchange_code_for_google_tokens,
    fetch_google_userinfo,
    issue_token_response,
    serialize_user,
    upsert_google_user,
    verify_google_id_token_payload,
)

router = APIRouter(prefix="/auth", tags=["auth"])


@router.get("/google/login", response_model=GoogleLoginURLResponse)
def google_login(
    redirect_after: str | None = Query(
        default=None, description="Optional frontend URL path to redirect after sign-in"
    ),
):
    """Return a Google OAuth authorization URL that automatically requests Calendar, Gmail & Drive."""
    auth_url, state, scopes = build_google_login_url(redirect_after=redirect_after)
    return GoogleLoginURLResponse(authorization_url=auth_url, state=state, scopes=scopes)


@router.get("/google/callback")
async def google_callback(
    code: str = Query(...),
    state: str = Query(...),
    db: Session = Depends(get_db),
):
    """OAuth 2.0 callback: exchanges code, stores encrypted Calendar/Gmail tokens, issues JWT."""
    state_payload = verify_oauth_state(state)
    token_data = await exchange_code_for_google_tokens(code)
    access_token = token_data.get("access_token")
    if not access_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Google did not return an access token.",
        )
    profile = await fetch_google_userinfo(access_token)
    user = upsert_google_user(
        db,
        google_sub=profile["sub"],
        email=profile["email"],
        full_name=profile.get("name"),
        avatar_url=profile.get("picture"),
        access_token=access_token,
        refresh_token=token_data.get("refresh_token"),
        scopes=token_data.get("scope", " ".join(settings.google_scopes)),
        expires_in=token_data.get("expires_in"),
    )
    tokens = issue_token_response(user, db)

    redirect_target = state_payload.get("redirect_after") or settings.frontend_url
    if redirect_target:
        fragment = urlencode(
            {
                "access_token": tokens.access_token,
                "refresh_token": tokens.refresh_token,
                "token_type": "bearer",
            }
        )
        return RedirectResponse(url=f"{redirect_target.rstrip('/')}/auth/callback#{fragment}")
    return tokens


@router.post("/google/token", response_model=TokenResponse)
async def google_token_exchange(
    payload: GoogleTokenExchangeRequest,
    db: Session = Depends(get_db),
):
    """Exchange a Google authorization code or ID token directly from the frontend SPA."""
    if payload.code:
        token_data = await exchange_code_for_google_tokens(
            payload.code, redirect_uri=payload.redirect_uri
        )
        access_token = token_data.get("access_token")
        if not access_token:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Google did not return an access token.",
            )
        profile = await fetch_google_userinfo(access_token)
        user = upsert_google_user(
            db,
            google_sub=profile["sub"],
            email=profile["email"],
            full_name=profile.get("name"),
            avatar_url=profile.get("picture"),
            access_token=access_token,
            refresh_token=token_data.get("refresh_token"),
            scopes=token_data.get("scope", " ".join(settings.google_scopes)),
            expires_in=token_data.get("expires_in"),
        )
        return issue_token_response(user, db)

    if payload.id_token:
        claims = verify_google_id_token_payload(payload.id_token)
        user = upsert_google_user(
            db,
            google_sub=claims["sub"],
            email=claims["email"],
            full_name=claims.get("name"),
            avatar_url=claims.get("picture"),
        )
        return issue_token_response(user, db)

    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail="Provide either 'code' (recommended for Calendar & Gmail access) or 'id_token'.",
    )


@router.post("/refresh", response_model=TokenResponse)
def refresh_access_token(
    payload: RefreshTokenRequest,
    db: Session = Depends(get_db),
):
    """Issue a fresh access & refresh token pair using a valid refresh token."""
    claims = decode_token(payload.refresh_token, expected_type="refresh")
    user = db.get(User, claims.get("sub"))
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or inactive.",
        )
    return issue_token_response(user, db)


@router.get("/me", response_model=UserRead)
def get_me(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return serialize_user(current_user, db)


@router.patch("/me", response_model=UserRead)
def update_me(
    payload: UserUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(current_user, field, value)
    db.commit()
    db.refresh(current_user)
    return serialize_user(current_user, db)


@router.get("/google/status", response_model=GoogleConnectionStatus)
def google_connection_status(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    oauth_account = (
        db.query(OAuthAccount)
        .filter(OAuthAccount.user_id == current_user.id, OAuthAccount.provider == "google")
        .first()
    )
    return build_google_connection_status(oauth_account)


@router.post("/logout", status_code=status.HTTP_200_OK)
def logout():
    """Stateless JWT logout endpoint; client should discard stored tokens."""
    return {"message": "Signed out successfully."}
