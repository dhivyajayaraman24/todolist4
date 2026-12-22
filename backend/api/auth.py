"""Provider-backed authentication routes."""

from __future__ import annotations

import secrets
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, HTTPException, Query, Response, status
from fastapi.responses import RedirectResponse
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from api import provider
from api.db import get_session
from api.membership import require_authorized_session, require_csrf_token
from api.preview_auth import SESSION_COOKIE_NAME
from api.session_store import SessionStore
from api.settings import Settings, get_settings

router = APIRouter()
SessionDependency = Annotated[AsyncSession, Depends(get_session)]
SettingsDependency = Annotated[Settings, Depends(get_settings)]

SAFE_SIGN_IN_PATH = "/?auth=sign-in"
SAFE_DENIED_PATH = "/?auth=sign-in&message=denied"
SAFE_UNAVAILABLE_PATH = "/?auth=sign-in&message=unavailable"


class AuthSessionResponse(BaseModel):
    """Session bootstrap response that excludes task content."""

    authenticated: bool
    csrf_token: str | None
    mode: str
    isolated_preview: bool


@router.get(
    "/api/auth/login",
    summary="Start provider login",
)
async def login(
    session: SessionDependency,
    settings: SettingsDependency,
) -> RedirectResponse:
    """Start work-account login through the server-side provider adapter."""
    state = secrets.token_urlsafe(32)
    nonce = secrets.token_urlsafe(32)
    code_verifier = secrets.token_urlsafe(48)
    redirect = provider.build_authorization_redirect(
        settings=settings,
        state=state,
        nonce=nonce,
        code_challenge=provider.pkce_challenge(code_verifier),
    )
    store = SessionStore(session)
    await store.create_auth_flow_state(
        state=state,
        nonce=nonce,
        code_verifier=code_verifier,
        return_path="/",
        expires_at=datetime.now(UTC) + timedelta(minutes=10),
    )
    await session.commit()
    return RedirectResponse(redirect.redirect_url, status_code=302)


@router.get(
    "/api/auth/callback",
    summary="Complete provider login",
)
async def callback(
    session: SessionDependency,
    settings: SettingsDependency,
    code: Annotated[str | None, Query(min_length=1)] = None,
    state: Annotated[str | None, Query(min_length=1)] = None,
    error: Annotated[str | None, Query()] = None,
) -> RedirectResponse:
    """Validate the provider callback before issuing an app session."""
    if error is not None or code is None or state is None:
        return _safe_redirect(SAFE_DENIED_PATH)
    store = SessionStore(session)
    flow = await store.consume_auth_flow_state(state)
    if flow is None:
        await session.rollback()
        return _safe_redirect(SAFE_DENIED_PATH)

    try:
        account = await provider.verify_callback(
            settings=settings,
            code=code,
            nonce=flow.nonce,
            code_verifier=flow.code_verifier,
        )
    except provider.ProviderSafeError as exc:
        await session.commit()
        if exc.category == provider.SAFE_ERROR_DENIED:
            return _safe_redirect(SAFE_DENIED_PATH)
        return _safe_redirect(SAFE_UNAVAILABLE_PATH)

    if account.membership_status != "active":
        await session.commit()
        return _safe_redirect(SAFE_DENIED_PATH)

    identity = await store.upsert_provider_identity(
        provider_name=account.provider_name,
        provider_subject=account.provider_subject,
        tenant_id=account.tenant_id,
        email=account.email,
        membership_status=account.membership_status,
        verified_at=account.verified_at,
    )
    identifier, _ = await store.create_session(
        identity_provenance="provider",
        provider_identity_id=identity.id,
        expires_at=datetime.now(UTC) + timedelta(hours=8),
        provider_name=account.provider_name,
        provider_subject=account.provider_subject,
        verification_state="verified",
        verification_nonce=flow.nonce,
    )
    await session.commit()
    redirect = _safe_redirect(flow.return_path)
    redirect.set_cookie(
        SESSION_COOKIE_NAME,
        identifier,
        httponly=True,
        secure=settings.is_hosted,
        samesite="lax",
        max_age=8 * 60 * 60,
    )
    return redirect


@router.get(
    "/api/auth/session",
    response_model=AuthSessionResponse,
    summary="Session bootstrap",
)
async def auth_session(
    response: Response,
    session: SessionDependency,
    settings: SettingsDependency,
    identifier: Annotated[
        str | None,
        Cookie(alias=SESSION_COOKIE_NAME),
    ] = None,
) -> AuthSessionResponse:
    """Return session state and a fresh CSRF token without task content."""
    response.headers["Cache-Control"] = "no-store"
    response_mode = "preview" if settings.preview_mode else "hosted"
    if identifier is None:
        return AuthSessionResponse(
            authenticated=False,
            csrf_token=None,
            mode=response_mode,
            isolated_preview=settings.preview_mode and not settings.is_hosted,
        )
    store = SessionStore(session)
    record = await store.get_session(identifier)
    if record is None:
        return AuthSessionResponse(
            authenticated=False,
            csrf_token=None,
            mode=response_mode,
            isolated_preview=settings.preview_mode and not settings.is_hosted,
        )
    await require_authorized_session(session, settings, identifier)
    token = await store.issue_csrf_token(identifier)
    await session.commit()
    return AuthSessionResponse(
        authenticated=True,
        csrf_token=token,
        mode=response_mode,
        isolated_preview=record.identity_provenance == "preview",
    )


@router.post(
    "/api/auth/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Logout",
)
async def logout(
    response: Response,
    session: SessionDependency,
    _: Annotated[None, Depends(require_csrf_token)],
    identifier: Annotated[
        str | None,
        Cookie(alias=SESSION_COOKIE_NAME),
    ] = None,
) -> Response:
    """Invalidate the current server session and clear its cookie."""
    if identifier is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED)
    invalidated = await SessionStore(session).invalidate_session(identifier)
    await session.commit()
    if not invalidated:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED)
    response.delete_cookie(SESSION_COOKIE_NAME, samesite="lax")
    return response


def _safe_redirect(path: str) -> RedirectResponse:
    allowed = {
        "/",
        SAFE_SIGN_IN_PATH,
        SAFE_DENIED_PATH,
        SAFE_UNAVAILABLE_PATH,
    }
    target = path if path in allowed else SAFE_SIGN_IN_PATH
    return RedirectResponse(target, status_code=302)


