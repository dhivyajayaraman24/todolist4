"""Preview-only authentication and credential disclosure routes."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from api.db import get_session
from api.passwords import verify_password
from api.session_store import SessionStore
from api.settings import Settings, get_settings

SESSION_COOKIE_NAME = "simpletodo_session"

router = APIRouter()
SessionDependency = Annotated[AsyncSession, Depends(get_session)]
SettingsDependency = Annotated[Settings, Depends(get_settings)]


class PreviewLoginRequest(BaseModel):
    """Credentials submitted by the preview sign-in form."""

    email: str = Field(min_length=3)
    password: str = Field(min_length=1)


class PreviewLoginResponse(BaseModel):
    """Safe response body for a successful preview sign-in."""

    ok: bool
    role: str


class PreviewCredentialsResponse(BaseModel):
    """Credential payload consumed only by the BuildIQ preview panel."""

    email: str
    password: str
    role: str


@router.post(
    "/api/auth/preview-login",
    response_model=PreviewLoginResponse,
    summary="Preview login",
)
async def preview_login(
    payload: PreviewLoginRequest,
    response: Response,
    session: SessionDependency,
    settings: SettingsDependency,
) -> PreviewLoginResponse:
    """Authenticate the configured preview account and set a session."""
    _ensure_preview(settings)
    store = SessionStore(session)
    account = await store.get_preview_account_by_email(
        payload.email.strip().lower(),
    )
    verified = False
    if account is not None:
        verified = await run_in_threadpool(
            verify_password,
            payload.password,
            account.password_hash,
        )
    if not verified:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    identifier, _ = await store.create_session(
        account_id=account.id,
        identity_provenance="preview",
        expires_at=datetime.now(UTC) + timedelta(hours=8),
        provider_name="preview",
        provider_subject=account.email,
        verification_state="verified",
    )
    await session.commit()
    response.set_cookie(
        SESSION_COOKIE_NAME,
        identifier,
        httponly=True,
        samesite="lax",
        max_age=8 * 60 * 60,
    )
    return PreviewLoginResponse(ok=True, role=account.role)


@router.get(
    "/api/preview/login-credentials",
    response_model=PreviewCredentialsResponse,
    summary="Preview credentials",
)
async def preview_login_credentials(
    response: Response,
    settings: SettingsDependency,
) -> PreviewCredentialsResponse:
    """Return configured credentials only for the BuildIQ panel."""
    response.headers["Cache-Control"] = "no-store"
    if not settings.preview_mode:
        _raise_no_store_not_found()
    if not settings.show_login_credentials:
        _raise_no_store_not_found()
    if (
        settings.seed_admin_email is None
        or settings.seed_admin_password is None
        or settings.seed_admin_role is None
    ):
        _raise_no_store_not_found()
    return PreviewCredentialsResponse(
        email=settings.seed_admin_email.strip().lower(),
        password=settings.seed_admin_password,
        role=settings.seed_admin_role.strip(),
    )


def _ensure_preview(settings: Settings) -> None:
    if not settings.preview_mode:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND)


def _raise_no_store_not_found() -> None:
    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        headers={"Cache-Control": "no-store"},
    )
