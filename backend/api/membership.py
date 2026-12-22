"""Shared task access boundary for sessions and provider membership."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import Cookie, Depends, Header, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from api import provider
from api.audit import AUDIT_ACCESS_DENIED, AuditRepository
from api.db import get_session
from api.preview_auth import SESSION_COOKIE_NAME
from api.session_store import SessionRecord, SessionStore, _coerce_utc_datetime
from api.settings import Settings, get_settings

POSITIVE_REUSE_WINDOW = timedelta(minutes=5)
ProviderMembershipVerifier = Callable[..., Awaitable[provider.ProviderAccount]]
SessionDependency = Annotated[AsyncSession, Depends(get_session)]
SettingsDependency = Annotated[Settings, Depends(get_settings)]
SessionCookie = Annotated[str | None, Cookie(alias=SESSION_COOKIE_NAME)]
CsrfHeader = Annotated[str | None, Header(alias="X-CSRF-Token")]


@dataclass(frozen=True)
class AuthorizedSession:
    """A session that has passed the current task access boundary."""

    record: SessionRecord
    isolated_preview: bool


def get_current_time() -> datetime:
    """Return the current UTC time for authorization checks."""
    return datetime.now(UTC)


def get_provider_membership_verifier() -> ProviderMembershipVerifier:
    """Return the provider membership verifier for access checks."""
    return provider.verify_membership


CurrentTimeDependency = Annotated[datetime, Depends(get_current_time)]
ProviderMembershipVerifierDependency = Annotated[
    ProviderMembershipVerifier,
    Depends(get_provider_membership_verifier),
]


async def require_authorized_session(
    session: SessionDependency,
    settings: SettingsDependency,
    current_time: CurrentTimeDependency,
    verify_membership: ProviderMembershipVerifierDependency,
    identifier: SessionCookie = None,
) -> AuthorizedSession:
    """Require a valid app session and active provider membership."""
    if identifier is None:
        await _raise_access_denied(
            session,
            status.HTTP_401_UNAUTHORIZED,
            "missing_session",
        )
    store = SessionStore(session)
    record = await store.get_session(identifier)
    if record is None:
        await _raise_access_denied(
            session,
            status.HTTP_401_UNAUTHORIZED,
            "invalid_session",
        )

    if record.identity_provenance == "preview":
        if settings.preview_mode and not settings.is_hosted:
            return AuthorizedSession(record=record, isolated_preview=True)
        await _raise_access_denied(
            session,
            status.HTTP_403_FORBIDDEN,
            "preview_not_allowed",
            record,
        )

    if record.identity_provenance != "provider":
        await _raise_access_denied(
            session,
            status.HTTP_403_FORBIDDEN,
            "unknown_identity_provenance",
            record,
        )
    if record.provider_identity_id is None:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE)

    identity = await store.get_provider_identity_by_id(
        record.provider_identity_id,
    )
    if identity is None:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE)
    if identity.inactive_recognized_at is not None:
        await store.invalidate_provider_sessions(identity.id)
        await _record_access_denial(
            session,
            "provider_inactive",
            record,
        )
        await session.commit()
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN)
    if _positive_evidence_is_fresh(
        identity.last_successful_verification_at,
        current_time,
    ):
        return AuthorizedSession(record=record, isolated_preview=False)

    try:
        account = await verify_membership(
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
                verified_at=current_time,
            )
            await store.invalidate_provider_sessions(identity.id)
            await _record_access_denial(
                session,
                "provider_denied",
                record,
            )
            await session.commit()
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN) from exc
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        ) from exc

    if account.membership_status != "active":
        await _raise_access_denied(
            session,
            status.HTTP_403_FORBIDDEN,
            "provider_inactive",
            record,
        )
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
        record = await store.get_session(identifier)
        await _record_access_denial(session, "csrf_failed", record)
        await session.commit()
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN)


def _positive_evidence_is_fresh(
    value: object,
    current_time: datetime | None = None,
) -> bool:
    if value is None:
        return False
    verified_at = _coerce_utc_datetime(value)
    now = current_time or datetime.now(UTC)
    return now - verified_at <= POSITIVE_REUSE_WINDOW


async def _raise_access_denied(
    session: AsyncSession,
    status_code: int,
    reason: str,
    record: SessionRecord | None = None,
) -> None:
    await _record_access_denial(session, reason, record)
    await session.commit()
    raise HTTPException(status_code=status_code)


async def _record_access_denial(
    session: AsyncSession,
    reason: str,
    record: SessionRecord | None,
) -> None:
    await AuditRepository(session).record_event(
        event_type=AUDIT_ACCESS_DENIED,
        reason=reason,
        account_id=None if record is None else record.account_id,
        provider_identity_id=(
            None if record is None else record.provider_identity_id
        ),
    )
