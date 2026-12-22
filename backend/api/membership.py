"""Shared task access boundary for sessions and provider membership."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import Cookie, Depends, Header, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from api import provider
from api.db import get_session
from api.preview_auth import SESSION_COOKIE_NAME
from api.session_store import SessionRecord, SessionStore, _coerce_utc_datetime
from api.settings import Settings, get_settings

POSITIVE_REUSE_WINDOW = timedelta(minutes=5)
SessionDependency = Annotated[AsyncSession, Depends(get_session)]
SettingsDependency = Annotated[Settings, Depends(get_settings)]
SessionCookie = Annotated[str | None, Cookie(alias=SESSION_COOKIE_NAME)]
CsrfHeader = Annotated[str | None, Header(alias="X-CSRF-Token")]


@dataclass(frozen=True)
class AuthorizedSession:
    """A session that has passed the current task access boundary."""

    record: SessionRecord
    isolated_preview: bool


async def require_authorized_session(
    session: SessionDependency,
    settings: SettingsDependency,
    identifier: SessionCookie = None,
) -> AuthorizedSession:
    """Require a valid app session and active provider membership."""
    if identifier is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED)
    store = SessionStore(session)
    record = await store.get_session(identifier)
    if record is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED)

    if record.identity_provenance == "preview":
        if settings.preview_mode and not settings.is_hosted:
            return AuthorizedSession(record=record, isolated_preview=True)
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN)

    if record.identity_provenance != "provider":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN)
    if record.provider_identity_id is None:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE)

    identity = await store.get_provider_identity_by_id(
        record.provider_identity_id,
    )
    if identity is None:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE)
    if identity.inactive_recognized_at is not None:
        await store.invalidate_provider_sessions(identity.id)
        await session.commit()
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN)
    if _positive_evidence_is_fresh(
        identity.last_successful_verification_at,
    ):
        return AuthorizedSession(record=record, isolated_preview=False)

    try:
        account = await provider.verify_membership(
            settings=settings,
            provider_name=identity.provider_name,
            provider_subject=identity.provider_subject,
        )
    except provider.ProviderSafeError as exc:
        if exc.category == provider.SAFE_ERROR_DENIED:
            await store.upsert_provider_identity(
                provider_name=identity.provider_name,
                provider_subject=identity.provider_subject,
                tenant_id=identity.tenant_id,
                email=identity.email,
                membership_status="inactive",
                verified_at=datetime.now(UTC),
            )
            await store.invalidate_provider_sessions(identity.id)
            await session.commit()
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN) from exc
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        ) from exc

    if account.membership_status != "active":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN)
    await store.upsert_provider_identity(
        provider_name=account.provider_name,
        provider_subject=account.provider_subject,
        tenant_id=account.tenant_id,
        email=account.email,
        membership_status=account.membership_status,
        verified_at=account.verified_at,
    )
    await session.commit()
    return AuthorizedSession(record=record, isolated_preview=False)


async def require_csrf_token(
    session: SessionDependency,
    identifier: SessionCookie = None,
    csrf_token: CsrfHeader = None,
) -> None:
    """Require a valid session-bound anti-forgery token."""
    if identifier is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED)
    store = SessionStore(session)
    if not await store.csrf_token_matches(identifier, csrf_token):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN)


def _positive_evidence_is_fresh(value: object) -> bool:
    if value is None:
        return False
    verified_at = _coerce_utc_datetime(value)
    return datetime.now(UTC) - verified_at <= POSITIVE_REUSE_WINDOW
