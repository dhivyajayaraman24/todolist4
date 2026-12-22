"""Seed preview login access and starter to-do records."""

from __future__ import annotations

import asyncio
import json
import sys
from dataclasses import dataclass

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from api.db import Database
from api.passwords import hash_password
from api.session_store import SessionStore
from api.settings import HOSTED_ENVIRONMENTS, Settings
from api.tasks_repository import COMPLETED_STATUS, OPEN_STATUS, TasksRepository

OPEN_TASKS = (
    (
        "starter-task-confirm-friday-supply-delivery",
        "Confirm Friday’s supply delivery",
    ),
    (
        "starter-task-restock-receipt-rolls",
        "Restock receipt rolls at the counter",
    ),
    (
        "starter-task-update-holiday-hours-sign",
        "Update the holiday hours sign",
    ),
)
COMPLETED_TASKS = (
    ("starter-task-send-week-invoices", "Send this week’s invoices"),
    (
        "starter-task-check-stockroom-inventory",
        "Check the stockroom inventory",
    ),
)
SAFE_FAILURE = (
    "Seed failed: unable to write preview data. Check database settings, "
    "permissions and preview-mode isolation."
)


@dataclass(frozen=True)
class SeedResult:
    """Summary of the records created or preserved by the seed command."""

    account_email: str | None
    tasks_seeded: int


class SeedConfigurationError(ValueError):
    """Raised when preview seed settings are incomplete or unsafe."""


async def seed_preview_data(settings: Settings) -> SeedResult:
    """Seed the configured preview account and starter tasks atomically."""
    _validate_seed_settings(settings)
    database = Database(settings)
    try:
        await database.initialize()
        async with database.transaction() as session:
            account_email = None
            if settings.seed_initial_login:
                account_email = await _seed_account(session, settings)
            tasks_seeded = await _seed_tasks(session)
            return SeedResult(
                account_email=account_email,
                tasks_seeded=tasks_seeded,
            )
    finally:
        await database.dispose()


def main() -> int:
    """CLI entrypoint for python -m api.seed_demo_access."""
    try:
        result = asyncio.run(seed_preview_data(Settings()))
    except SeedConfigurationError as exc:
        print(f"Seed configuration error: {exc}", file=sys.stderr)
        return 2
    except (OSError, RuntimeError, SQLAlchemyError):
        print(SAFE_FAILURE, file=sys.stderr)
        return 1

    print(
        json.dumps(
            {
                "accountEmail": result.account_email,
                "tasksSeeded": result.tasks_seeded,
            },
            sort_keys=True,
        )
    )
    return 0


def _validate_seed_settings(settings: Settings) -> None:
    if not settings.preview_mode:
        raise SeedConfigurationError("PREVIEW_MODE=true is required.")
    if settings.app_environment in HOSTED_ENVIRONMENTS:
        raise SeedConfigurationError("Hosted environments cannot be seeded.")
    if settings.seed_initial_login:
        missing = [
            name
            for name, value in (
                ("SEED_ADMIN_EMAIL", settings.seed_admin_email),
                ("SEED_ADMIN_PASSWORD", settings.seed_admin_password),
                ("SEED_ADMIN_ROLE", settings.seed_admin_role),
            )
            if value is None or not value.strip()
        ]
        if missing:
            raise SeedConfigurationError(
                f"Missing required preview account settings: "
                f"{', '.join(missing)}."
            )


async def _seed_account(
    session: AsyncSession,
    settings: Settings,
) -> str:
    email = _normalize_email(settings.seed_admin_email)
    password = _required_value(settings.seed_admin_password)
    role = _required_value(settings.seed_admin_role)
    store = SessionStore(session)
    existing = await store.get_preview_account_by_email(email)
    new_hash = hash_password(password)
    if existing is None:
        await store.upsert_preview_account(
            email=email,
            password_hash=new_hash,
            role=role,
            initial_login=True,
        )
        return email
    if settings.seed_admin_force_reset:
        await store.update_preview_account_password_hash(
            existing.id,
            new_hash,
        )
    return email


async def _seed_tasks(session: AsyncSession) -> int:
    total = 0
    for seed_key, title in OPEN_TASKS:
        total += await _seed_task(session, seed_key, title, OPEN_STATUS)
    for seed_key, title in COMPLETED_TASKS:
        total += await _seed_task(session, seed_key, title, COMPLETED_STATUS)
    return total


async def _seed_task(
    session: AsyncSession,
    seed_key: str,
    title: str,
    status: str,
) -> int:
    created = await TasksRepository(session).seed_starter_task(
        seed_key=seed_key,
        title=title,
        status=status,
    )
    return int(created)


def _normalize_email(value: str | None) -> str:
    return _required_value(value).strip().lower()


def _required_value(value: str | None) -> str:
    if value is None or not value.strip():
        raise SeedConfigurationError("Required seed setting is blank.")
    return value.strip()


if __name__ == "__main__":
    raise SystemExit(main())
