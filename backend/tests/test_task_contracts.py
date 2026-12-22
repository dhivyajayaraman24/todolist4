"""Contract tests for task request and response behavior."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest import TestCase

import httpx
import pytest
from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from sqlalchemy.exc import SQLAlchemyError

from api.db import Database, get_session
from api.main import (
    http_exception_handler,
    sqlalchemy_exception_handler,
    validation_exception_handler,
)
from api.preview_auth import SESSION_COOKIE_NAME
from api.session_store import SessionStore
from api.settings import Settings, get_settings
from api.tasks import router as tasks_router

UNUSED_HASH = "contract-test-hash"


def _sqlite_url(path: Path) -> str:
    return f"sqlite+aiosqlite:///{path}"


def _settings(path: Path) -> Settings:
    return Settings(
        APP_ENV="preview",
        DATABASE_URL=_sqlite_url(path),
        PREVIEW_MODE=True,
    )


@asynccontextmanager
async def _client(
    settings: Settings,
    database: Database,
) -> AsyncIterator[httpx.AsyncClient]:
    app = FastAPI()
    app.include_router(tasks_router)
    app.add_exception_handler(HTTPException, http_exception_handler)
    app.add_exception_handler(
        RequestValidationError,
        validation_exception_handler,
    )
    app.add_exception_handler(SQLAlchemyError, sqlalchemy_exception_handler)

    async def override_session():
        async with database.session() as session:
            yield session

    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_session] = override_session
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(
        transport=transport,
        base_url="http://testserver",
    ) as client:
        yield client


async def _preview_session(database: Database) -> tuple[str, str]:
    async with database.transaction() as session:
        store = SessionStore(session)
        account = await store.upsert_preview_account(
            email="operator@example.com",
            password_hash=UNUSED_HASH,
            role="employee",
            initial_login=False,
        )
        identifier, _ = await store.create_session(
            account_id=account.id,
            identity_provenance="preview",
            expires_at=datetime.now(UTC) + timedelta(hours=1),
            provider_name="preview",
            provider_subject=account.email,
            verification_state="verified",
        )
        csrf_token = await store.issue_csrf_token(identifier)
    return identifier, csrf_token


@pytest.mark.asyncio
async def test_task_create_contract_rejects_blank_invalid_and_empty_payloads(
    tmp_path,
) -> None:
    """feature_id: bf9f3aea6fba41339361f909678b942e
    run_id: bf9f3aea6fba41339361f909678b942e
    task_id: TASK-005
    acceptance_criterion: AC-009
    Verifies task title trim plus blank, empty and invalid-shape rejection.
    """
    case = TestCase()
    settings = _settings(tmp_path / "create-contract.sqlite3")
    database = Database(settings)
    await database.initialize()
    try:
        identifier, csrf_token = await _preview_session(database)
        async with _client(settings, database) as client:
            client.cookies.set(SESSION_COOKIE_NAME, identifier)

            created = await client.post(
                "/api/tasks",
                json={"title": "  Confirm opening checklist  "},
                headers={"X-CSRF-Token": csrf_token},
            )
            empty_object = await client.post(
                "/api/tasks",
                json={},
                headers={"X-CSRF-Token": csrf_token},
            )
            extra_field = await client.post(
                "/api/tasks",
                json={"title": "Clean counter", "status": "completed"},
                headers={"X-CSRF-Token": csrf_token},
            )
            non_string = await client.post(
                "/api/tasks",
                json={"title": 42},
                headers={"X-CSRF-Token": csrf_token},
            )
            blank = await client.post(
                "/api/tasks",
                json={"title": "   "},
                headers={"X-CSRF-Token": csrf_token},
            )

        case.assertEqual(created.status_code, 201)
        case.assertEqual(created.json()["title"], "Confirm opening checklist")
        for response in (empty_object, extra_field, non_string, blank):
            case.assertEqual(response.status_code, 422)
            case.assertEqual(response.json()["code"], "invalid_task_payload")
            case.assertNotIn("Clean counter", response.text)
            case.assertNotIn("   ", response.text)
    finally:
        await database.dispose()


@pytest.mark.asyncio
async def test_task_list_groups_open_before_completed_without_hiding_empty(
    tmp_path,
) -> None:
    """feature_id: bf9f3aea6fba41339361f909678b942e
    run_id: bf9f3aea6fba41339361f909678b942e
    task_id: TASK-005
    acceptance_criterion: AC-009
    Verifies empty list contract and ordering across open/completed groups.
    """
    case = TestCase()
    settings = _settings(tmp_path / "list-contract.sqlite3")
    database = Database(settings)
    await database.initialize()
    try:
        identifier, csrf_token = await _preview_session(database)
        async with _client(settings, database) as client:
            client.cookies.set(SESSION_COOKIE_NAME, identifier)

            empty = await client.get("/api/tasks")
            first_response = await client.post(
                "/api/tasks",
                json={"title": "Prepare deposit bag"},
                headers={"X-CSRF-Token": csrf_token},
            )
            first = first_response.json()
            second_response = await client.post(
                "/api/tasks",
                json={"title": "Restock front desk pens"},
                headers={"X-CSRF-Token": csrf_token},
            )
            second = second_response.json()
            await client.put(
                f"/api/tasks/{first['id']}/completion",
                headers={"X-CSRF-Token": csrf_token},
            )
            ordered = await client.get("/api/tasks")

        case.assertEqual(empty.status_code, 200)
        case.assertEqual(empty.json(), [])
        case.assertEqual(ordered.status_code, 200)
        case.assertEqual(
            [(task["id"], task["status"]) for task in ordered.json()],
            [(second["id"], "open"), (first["id"], "completed")],
        )
        case.assertEqual(ordered.headers["cache-control"], "no-store")
    finally:
        await database.dispose()


@pytest.mark.asyncio
async def test_completion_contract_handles_repeat_unknown_and_bad_payload(
    tmp_path,
) -> None:
    """feature_id: bf9f3aea6fba41339361f909678b942e
    run_id: bf9f3aea6fba41339361f909678b942e
    task_id: TASK-005
    acceptance_criterion: AC-009
    Verifies repeated completion, unknown IDs and non-empty bodies.
    """
    case = TestCase()
    settings = _settings(tmp_path / "completion-contract.sqlite3")
    database = Database(settings)
    await database.initialize()
    try:
        identifier, csrf_token = await _preview_session(database)
        async with _client(settings, database) as client:
            client.cookies.set(SESSION_COOKIE_NAME, identifier)
            task_response = await client.post(
                "/api/tasks",
                json={"title": "Call the afternoon courier"},
                headers={"X-CSRF-Token": csrf_token},
            )
            task = task_response.json()

            first = await client.put(
                f"/api/tasks/{task['id']}/completion",
                headers={"X-CSRF-Token": csrf_token},
            )
            repeat = await client.put(
                f"/api/tasks/{task['id']}/completion",
                headers={"X-CSRF-Token": csrf_token},
            )
            unknown = await client.put(
                "/api/tasks/00000000-0000-0000-0000-000000000001/completion",
                headers={"X-CSRF-Token": csrf_token},
            )
            bad_payload = await client.put(
                f"/api/tasks/{task['id']}/completion",
                json={"completed": True},
                headers={"X-CSRF-Token": csrf_token},
            )

        case.assertEqual(first.status_code, 200)
        case.assertEqual(repeat.status_code, 200)
        case.assertEqual(first.json(), repeat.json())
        case.assertEqual(first.json()["status"], "completed")
        case.assertEqual(unknown.status_code, 404)
        case.assertEqual(unknown.json()["code"], "task_not_found")
        case.assertEqual(bad_payload.status_code, 422)
        case.assertEqual(
            bad_payload.json()["code"],
            "invalid_completion_payload",
        )
    finally:
        await database.dispose()
