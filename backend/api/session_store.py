"""Opaque server-side session persistence."""

from __future__ import annotations

import hashlib
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


@dataclass(frozen=True)
class PreviewAccountRecord:
    """A preview-only account separate from provider identities."""

    id: str
    email: str
    password_hash: str
    role: str
    initial_login: bool


@dataclass(frozen=True)
class SessionRecord:
    """A server-side session loaded from its opaque identifier."""

    id: str
    account_id: str | None
    provider_identity_id: str | None
    identity_provenance: str
    expires_at: Any
    invalidated_at: Any | None
    provider_name: str | None
    provider_subject: str | None
    verification_state: str | None
    verification_nonce: str | None


class SessionStore:
    """Manage preview accounts, provider state and opaque sessions."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def upsert_preview_account(
        self,
        *,
        email: str,
        password_hash: str,
        role: str,
        initial_login: bool,
    ) -> PreviewAccountRecord:
        """Create a preview account if it does not already exist."""
        existing = await self.get_preview_account_by_email(email)
        if existing is not None:
            return existing
        account_id = str(uuid4())
        await self.session.execute(
            text(
                """
                INSERT INTO preview_account (
                    id,
                    email,
                    password_hash,
                    role,
                    initial_login
                )
                VALUES (
                    :id,
                    :email,
                    :password_hash,
                    :role,
                    :initial_login
                )
                """
            ),
            {
                "id": account_id,
                "email": email,
                "password_hash": password_hash,
                "role": role,
                "initial_login": initial_login,
            },
        )
        account = await self.get_preview_account_by_email(email)
        if account is None:
            raise RuntimeError("Preview account could not be loaded.")
        return account

    async def get_preview_account_by_email(
        self,
        email: str,
    ) -> PreviewAccountRecord | None:
        """Load a preview account by email address."""
        result = await self.session.execute(
            text(
                """
                SELECT id, email, password_hash, role, initial_login
                FROM preview_account
                WHERE email = :email
                """
            ),
            {"email": email},
        )
        row = result.mappings().one_or_none()
        if row is None:
            return None
        return PreviewAccountRecord(
            id=row["id"],
            email=row["email"],
            password_hash=row["password_hash"],
            role=row["role"],
            initial_login=bool(row["initial_login"]),
        )

    async def update_preview_account_password_hash(
        self,
        account_id: str,
        password_hash: str,
    ) -> None:
        """Update an existing preview account password hash."""
        await self.session.execute(
            text(
                """
                UPDATE preview_account
                SET password_hash = :password_hash,
                    updated_at = :updated_at
                WHERE id = :id
                """
            ),
            {
                "id": account_id,
                "password_hash": password_hash,
                "updated_at": datetime.now(UTC),
            },
        )

    async def create_session(
        self,
        *,
        identity_provenance: str,
        expires_at: datetime,
        account_id: str | None = None,
        provider_identity_id: str | None = None,
        provider_name: str | None = None,
        provider_subject: str | None = None,
        verification_state: str | None = None,
        verification_nonce: str | None = None,
    ) -> tuple[str, SessionRecord]:
        """Create a session and return its one-time opaque identifier."""
        identifier = secrets.token_urlsafe(32)
        session_id = str(uuid4())
        await self.session.execute(
            text(
                """
                INSERT INTO server_session (
                    id,
                    session_digest,
                    account_id,
                    provider_identity_id,
                    identity_provenance,
                    expires_at,
                    provider_name,
                    provider_subject,
                    verification_state,
                    verification_nonce
                )
                VALUES (
                    :id,
                    :session_digest,
                    :account_id,
                    :provider_identity_id,
                    :identity_provenance,
                    :expires_at,
                    :provider_name,
                    :provider_subject,
                    :verification_state,
                    :verification_nonce
                )
                """
            ),
            {
                "id": session_id,
                "session_digest": digest_identifier(identifier),
                "account_id": account_id,
                "provider_identity_id": provider_identity_id,
                "identity_provenance": identity_provenance,
                "expires_at": expires_at,
                "provider_name": provider_name,
                "provider_subject": provider_subject,
                "verification_state": verification_state,
                "verification_nonce": verification_nonce,
            },
        )
        record = await self._get_session_by_identifier(identifier)
        if record is None:
            raise RuntimeError("Created session could not be loaded.")
        return identifier, record

    async def get_session(self, identifier: str) -> SessionRecord | None:
        """Load a valid, unexpired session by opaque identifier."""
        record = await self._get_session_by_identifier(identifier)
        if record is None:
            return None
        if _coerce_utc_datetime(record.expires_at) <= datetime.now(UTC):
            return None
        return record

    async def _get_session_by_identifier(
        self,
        identifier: str,
    ) -> SessionRecord | None:
        result = await self.session.execute(
            text(
                """
                SELECT
                    id,
                    account_id,
                    provider_identity_id,
                    identity_provenance,
                    expires_at,
                    invalidated_at,
                    provider_name,
                    provider_subject,
                    verification_state,
                    verification_nonce
                FROM server_session
                WHERE session_digest = :session_digest
                    AND invalidated_at IS NULL
                """
            ),
            {"session_digest": digest_identifier(identifier)},
        )
        row = result.mappings().one_or_none()
        if row is None:
            return None
        return _session_from_mapping(row)

    async def invalidate_session(self, identifier: str) -> bool:
        """Invalidate a session by opaque identifier."""
        result = await self.session.execute(
            text(
                """
                UPDATE server_session
                SET invalidated_at = :invalidated_at
                WHERE session_digest = :session_digest
                    AND invalidated_at IS NULL
                """
            ),
            {
                "session_digest": digest_identifier(identifier),
                "invalidated_at": datetime.now(UTC),
            },
        )
        return result.rowcount == 1


def digest_identifier(identifier: str) -> str:
    """Return the server-side digest stored for a session identifier."""
    return hashlib.sha256(identifier.encode("utf-8")).hexdigest()


def _session_from_mapping(row: Any) -> SessionRecord:
    """Convert a SQLAlchemy mapping to a session record."""
    return SessionRecord(
        id=row["id"],
        account_id=row["account_id"],
        provider_identity_id=row["provider_identity_id"],
        identity_provenance=row["identity_provenance"],
        expires_at=row["expires_at"],
        invalidated_at=row["invalidated_at"],
        provider_name=row["provider_name"],
        provider_subject=row["provider_subject"],
        verification_state=row["verification_state"],
        verification_nonce=row["verification_nonce"],
    )


def _coerce_utc_datetime(value: Any) -> datetime:
    """Normalize database datetime values for portable comparisons."""
    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value.astimezone(UTC)
    if isinstance(value, str):
        normalized = value.replace("Z", "+00:00")
        parsed = datetime.fromisoformat(normalized)
        if parsed.tzinfo is None:
            return parsed.replace(tzinfo=UTC)
        return parsed.astimezone(UTC)
    raise TypeError("Unsupported session expiry value.")
