"""Tests for the shared task database repository."""

from pathlib import Path
from unittest import TestCase

import pytest

from api.db import Database
from api.settings import Settings
from api.tasks_repository import COMPLETED_STATUS, OPEN_STATUS, TasksRepository


def _sqlite_url(path: Path) -> str:
    return f"sqlite+aiosqlite:///{path}"


async def _create_database(path: Path) -> Database:
    settings = Settings(
        APP_ENV="test",
        DATABASE_URL=_sqlite_url(path),
        PREVIEW_MODE=False,
    )
    database = Database(settings)
    await database.initialize()
    return database


def test_local_sqlite_fallback_is_backend_scoped(monkeypatch, tmp_path) -> None:
    """feature_id: 5109b88d7dcc48cdb98d5286f458b5cc
    run_id: 5109b88d7dcc48cdb98d5286f458b5cc
    task_id: TASK-002
    acceptance_criterion: AC-002
    Verifies app and seed helpers resolve the same cwd-independent database.
    """
    settings = Settings(APP_ENV="local")
    first_url = settings.sqlalchemy_database_url

    monkeypatch.chdir(tmp_path)
    second_url = Settings(APP_ENV="local").sqlalchemy_database_url

    case = TestCase()
    case.assertEqual(first_url, second_url)
    case.assertTrue(first_url.endswith("/backend/simpletodo.sqlite3"))


@pytest.mark.asyncio
async def test_repository_creates_lists_and_completes_once(tmp_path) -> None:
    """feature_id: 5109b88d7dcc48cdb98d5286f458b5cc
    run_id: 5109b88d7dcc48cdb98d5286f458b5cc
    task_id: TASK-002
    acceptance_criterion: AC-002
    Verifies open creation, grouped listing and one-time completion.
    """
    database = await _create_database(tmp_path / "tasks.sqlite3")
    try:
        async with database.transaction() as session:
            repository = TasksRepository(session)
            completed_task = await repository.create_task("Wash filters")
            open_task = await repository.create_task("Buy lemons")

            first_completion = await repository.complete_task(
                completed_task.id
            )
            second_completion = await repository.complete_task(
                completed_task.id
            )
            tasks = await repository.list_tasks()

        case = TestCase()
        case.assertEqual(completed_task.status, OPEN_STATUS)
        case.assertEqual(open_task.status, OPEN_STATUS)
        case.assertIs(first_completion.transitioned, True)
        case.assertIsNotNone(first_completion.task)
        case.assertEqual(first_completion.task.status, COMPLETED_STATUS)
        case.assertIs(second_completion.transitioned, False)
        case.assertIsNotNone(second_completion.task)
        case.assertEqual(second_completion.task.status, COMPLETED_STATUS)
        case.assertEqual(
            [task.id for task in tasks],
            [open_task.id, completed_task.id],
        )
    finally:
        await database.dispose()
