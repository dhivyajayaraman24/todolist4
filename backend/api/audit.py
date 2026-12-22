"""Restricted structured audit persistence."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from api.telemetry import current_request_id

AUDIT_ACCESS_DENIED = "access_denied"
AUDIT_TASK_CREATED = "task_created"
AUDIT_TASK_COMPLETED = "task_completed"


class AuditRepository:
    """Write safe audit events inside the caller's transaction."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def record_event(
        self,
        *,
        event_type: str,
        reason: str,
        account_id: str | None = None,
        provider_identity_id: str | None = None,
        task_id: str | None = None,
        metadata: dict[str, str] | None = None,
    ) -> None:
        """Persist an audit event without request bodies or secrets."""
        await self.session.execute(
            text(
                """
                INSERT INTO audit_event (
                    id,
                    event_type,
                    reason,
                    account_id,
                    provider_identity_id,
                    task_id,
                    occurred_at,
                    metadata
                )
                VALUES (
                    :id,
                    :event_type,
                    :reason,
                    :account_id,
                    :provider_identity_id,
                    :task_id,
                    :occurred_at,
                    :metadata
                )
                """
            ),
            {
                "id": str(uuid4()),
                "event_type": event_type,
                "reason": reason,
                "account_id": account_id,
                "provider_identity_id": provider_identity_id,
                "task_id": task_id,
                "occurred_at": datetime.now(UTC),
                "metadata": _safe_metadata(metadata),
            },
        )


def _safe_metadata(metadata: dict[str, str] | None) -> str | None:
    if not metadata:
        metadata = {}
    else:
        metadata = dict(metadata)
    request_id = current_request_id()
    if request_id is not None:
        metadata.setdefault("request_id", request_id)
    safe_items: dict[str, str] = {}
    for key, value in metadata.items():
        if _safe_label(key) and _safe_label(value):
            safe_items[key] = value
    if not safe_items:
        return None
    return json.dumps(safe_items, sort_keys=True)


def _safe_label(value: Any) -> bool:
    allowed = {"_", "-", ".", ":"}
    if not isinstance(value, str) or not value:
        return False
    return (
        all(character.isalnum() or character in allowed for character in value)
    )
