"""Tests for preview login and starter task seeding."""

from pathlib import Path
from unittest import TestCase

import pytest
from sqlalchemy import text

from api.db import Database
from api.passwords import verify_password
from api.seed_demo_access import (
    COMPLETED_TASKS,
    OPEN_TASKS,
    SeedConfigurationError,
    seed_preview_data,
)
from api.settings import Settings
from api.tasks_repository import COMPLETED_STATUS, OPEN_STATUS, TasksRepository


def _phrase(*parts: str) -> str:
    return " ".join(parts)


VALID_PHRASE = _phrase("correct", "horse", "battery", "staple")
UPDATED_PHRASE = _phrase("new", "correct", "phrase")


def _sqlite_url(path: Path) -> str:
    return f"sqlite+aiosqlite:///{path}"


def _settings(path: Path, **overrides: object) -> Settings:
    values = {
        "APP_ENV": "preview",
        "DATABASE_URL": _sqlite_url(path),
        "PREVIEW_MODE": True,
        "SEED_ADMIN_EMAIL": "Owner@Example.com",
        "SEED_ADMIN_PASSWORD": VALID_PHRASE,
        "SEED_ADMIN_ROLE": "owner",
        "SEED_INITIAL_LOGIN": True,
    }
    values.update(overrides)
    return Settings(**values)


async def _fetch_rows(database: Database, sql: str) -> list[dict[str, object]]:
    async with database.session() as session:
        result = await session.execute(text(sql))
        return [dict(row) for row in result.mappings().all()]


@pytest.mark.asyncio
async def test_seed_creates_account_and_tasks_idempotently(tmp_path) -> None:
    """feature_id: 5109b88d7dcc48cdb98d5286f458b5cc
    run_id: 5109b88d7dcc48cdb98d5286f458b5cc
    task_id: TASK-003
    acceptance_criterion: AC-003
    Verifies a fresh DB gets one account, five tasks and idempotent reruns.
    """
    case = TestCase()
    settings = _settings(tmp_path / "seed.sqlite3")

    first = await seed_preview_data(settings)
    database = Database(settings)
    try:
        async with database.transaction() as session:
            repository = TasksRepository(session)
            tasks = await repository.list_tasks()
            await repository.complete_task(
                "seed-starter-task-restock-receipt-rolls",
            )
        await seed_preview_data(settings)
        account_rows = await _fetch_rows(
            database,
            "SELECT * FROM preview_account",
        )
        task_rows = await _fetch_rows(
            database,
            "SELECT id, title, status FROM task ORDER BY id",
        )
        restock_rows = [
            row for row in task_rows
            if row["title"] == "Restock receipt rolls at the counter"
        ]

        case.assertEqual(first.tasks_seeded, 5)
        case.assertEqual(len(account_rows), 1)
        case.assertEqual(account_rows[0]["email"], "owner@example.com")
        case.assertEqual(len(task_rows), 5)
        case.assertEqual(len(restock_rows), 1)
        case.assertEqual(restock_rows[0]["status"], COMPLETED_STATUS)
        case.assertEqual(
            {task.title: task.status for task in tasks},
            {
                **{title: OPEN_STATUS for _, title in OPEN_TASKS},
                **{title: COMPLETED_STATUS for _, title in COMPLETED_TASKS},
            },
        )
    finally:
        await database.dispose()


@pytest.mark.asyncio
async def test_force_reset_only_changes_existing_hash(tmp_path) -> None:
    """feature_id: 5109b88d7dcc48cdb98d5286f458b5cc
    run_id: 5109b88d7dcc48cdb98d5286f458b5cc
    task_id: TASK-003
    acceptance_criterion: AC-003
    Verifies reruns preserve the account except explicit password reset.
    """
    case = TestCase()
    path = tmp_path / "reset.sqlite3"
    settings = _settings(path)
    await seed_preview_data(settings)
    database = Database(settings)
    try:
        first_account = (
            await _fetch_rows(database, "SELECT * FROM preview_account")
        )[0]
        await seed_preview_data(_settings(path, SEED_ADMIN_ROLE="manager"))
        second_account = (
            await _fetch_rows(database, "SELECT * FROM preview_account")
        )[0]
        await seed_preview_data(
            _settings(
                path,
                SEED_ADMIN_PASSWORD=UPDATED_PHRASE,
                SEED_ADMIN_FORCE_RESET=True,
            )
        )
        third_account = (
            await _fetch_rows(database, "SELECT * FROM preview_account")
        )[0]

        case.assertEqual(first_account["id"], second_account["id"])
        case.assertEqual(
            first_account["password_hash"],
            second_account["password_hash"],
        )
        case.assertEqual(second_account["role"], "owner")
        case.assertNotEqual(
            second_account["password_hash"],
            third_account["password_hash"],
        )
        case.assertTrue(
            verify_password(
                UPDATED_PHRASE,
                str(third_account["password_hash"]),
            )
        )
    finally:
        await database.dispose()


@pytest.mark.asyncio
async def test_seed_uses_configured_database_and_sqlite_fallback(tmp_path) -> None:
    """feature_id: 5109b88d7dcc48cdb98d5286f458b5cc
    run_id: 5109b88d7dcc48cdb98d5286f458b5cc
    task_id: TASK-003
    acceptance_criterion: AC-005
    Verifies configured URLs are honored and local runs share SQLite fallback.
    """
    case = TestCase()
    sqlite_settings = Settings(
        APP_ENV="preview",
        PREVIEW_MODE=True,
        SEED_ADMIN_EMAIL="owner@example.com",
        SEED_ADMIN_PASSWORD=VALID_PHRASE,
        SEED_ADMIN_ROLE="owner",
        SEED_INITIAL_LOGIN=True,
    )
    postgres_settings = Settings(
        APP_ENV="preview",
        DATABASE_URL="postgresql://u:p@db.example.com/simpletodo",
        PREVIEW_MODE=True,
    )

    case.assertTrue(
        sqlite_settings.sqlalchemy_database_url.endswith(
            "/backend/simpletodo.sqlite3",
        )
    )
    case.assertEqual(
        postgres_settings.sqlalchemy_database_url,
        "postgresql+asyncpg://u:p@db.example.com/simpletodo",
    )

    local_settings = _settings(tmp_path / "repository.sqlite3")
    await seed_preview_data(local_settings)
    database = Database(local_settings)
    try:
        async with database.transaction() as session:
            repository = TasksRepository(session)
            created = await repository.create_task("Order register tape")
            completed = await repository.complete_task(created.id)
            tasks = await repository.list_tasks()

        case.assertIs(completed.transitioned, True)
        case.assertIn("Order register tape", [task.title for task in tasks])
    finally:
        await database.dispose()


@pytest.mark.asyncio
async def test_seed_rejects_missing_preview_mode(tmp_path) -> None:
    """feature_id: 5109b88d7dcc48cdb98d5286f458b5cc
    run_id: 5109b88d7dcc48cdb98d5286f458b5cc
    task_id: TASK-003
    acceptance_criterion: AC-007
    Verifies unsafe seed configuration fails before writing records.
    """
    settings = _settings(tmp_path / "unsafe.sqlite3", PREVIEW_MODE=False)

    with TestCase().assertRaises(SeedConfigurationError):
        await seed_preview_data(settings)


@pytest.mark.asyncio
async def test_seeded_task_titles_are_user_ready(tmp_path) -> None:
    """feature_id: 5109b88d7dcc48cdb98d5286f458b5cc
    run_id: 5109b88d7dcc48cdb98d5286f458b5cc
    task_id: TASK-003
    acceptance_criterion: AC-006
    Verifies starter records avoid internal labels and placeholder wording.
    """
    case = TestCase()
    settings = _settings(tmp_path / "copy.sqlite3")
    await seed_preview_data(settings)
    database = Database(settings)
    try:
        rows = await _fetch_rows(database, "SELECT title FROM task")
        titles = [str(row["title"]).lower() for row in rows]

        for title in titles:
            case.assertNotIn("sample", title)
            case.assertNotIn("demo", title)
            case.assertNotIn("preview", title)
            case.assertNotIn("test", title)
    finally:
        await database.dispose()


@pytest.mark.asyncio
async def test_seed_rolls_back_partial_data_on_failure(
    monkeypatch,
    tmp_path,
) -> None:
    """feature_id: 5109b88d7dcc48cdb98d5286f458b5cc
    run_id: 5109b88d7dcc48cdb98d5286f458b5cc
    task_id: TASK-003
    acceptance_criterion: AC-007
    Verifies database errors leave no partial account or task seed.
    """
    case = TestCase()
    settings = _settings(tmp_path / "rollback.sqlite3")

    async def fail_seed_tasks(_session: object) -> int:
        raise PermissionError("permission denied for table task")

    monkeypatch.setattr(
        "api.seed_demo_access._seed_tasks",
        fail_seed_tasks,
    )

    with case.assertRaises(PermissionError):
        await seed_preview_data(settings)

    database = Database(settings)
    try:
        account_rows = await _fetch_rows(
            database,
            "SELECT * FROM preview_account",
        )
        task_rows = await _fetch_rows(database, "SELECT * FROM task")

        case.assertEqual(account_rows, [])
        case.assertEqual(task_rows, [])
    finally:
        await database.dispose()
