"""API tests for shared task listing, creation and completion."""

from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest import TestCase

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.testclient import TestClient
from sqlalchemy import text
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

UNUSED_TASK_API_HASH = "-".join(("not", "used", "by", "task", "api"))


def _sqlite_url(path: Path) -> str:
    return f"sqlite+aiosqlite:///{path}"


def _settings(path: Path) -> Settings:
    return Settings(
        APP_ENV="preview",
        DATABASE_URL=_sqlite_url(path),
        PREVIEW_MODE=True,
    )


def _client(settings: Settings, database: Database) -> TestClient:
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
    return TestClient(app)


async def _create_preview_session(
    database: Database,
    email: str,
) -> tuple[str, str]:
    async with database.transaction() as session:
        store = SessionStore(session)
        account = await store.upsert_preview_account(
            email=email,
            password_hash=UNUSED_TASK_API_HASH,
            role="employee",
            initial_login=False,
        )
        identifier, _ = await store.create_session(
            account_id=account.id,
            identity_provenance="preview",
            expires_at=datetime.now(UTC) + timedelta(hours=1),
            provider_name="preview",
            provider_subject=email,
            verification_state="verified",
        )
        csrf_token = await store.issue_csrf_token(identifier)
    return identifier, csrf_token


def _with_session(client: TestClient, identifier: str) -> TestClient:
    client.cookies.set(SESSION_COOKIE_NAME, identifier)
    return client


@pytest.mark.asyncio
async def test_authorized_create_trims_and_blank_rejects(tmp_path) -> None:
    """feature_id: bf9f3aea6fba41339361f909678b942e
    run_id: bf9f3aea6fba41339361f909678b942e
    task_id: TASK-002
    acceptance_criterion: AC-002
    Verifies list, trimmed create and blank-title rejection via the API.
    """
    case = TestCase()
    settings = _settings(tmp_path / "create.sqlite3")
    database = Database(settings)
    await database.initialize()
    try:
        identifier, csrf_token = await _create_preview_session(
            database,
            "alex@example.com",
        )
        client = _with_session(_client(settings, database), identifier)

        empty_response = client.get("/api/tasks")
        create_response = client.post(
            "/api/tasks",
            json={"title": "  Confirm Monday staffing  "},
            headers={"X-CSRF-Token": csrf_token},
        )
        blank_response = client.post(
            "/api/tasks",
            json={"title": "   "},
            headers={"X-CSRF-Token": csrf_token},
        )
        final_list_response = client.get("/api/tasks")

        case.assertEqual(empty_response.status_code, 200)
        case.assertEqual(empty_response.json(), [])
        case.assertEqual(create_response.status_code, 201)
        case.assertEqual(
            create_response.json(),
            {
                "id": create_response.json()["id"],
                "title": "Confirm Monday staffing",
                "status": "open",
            },
        )
        case.assertEqual(blank_response.status_code, 422)
        case.assertNotIn("   ", blank_response.text)
        case.assertEqual(len(final_list_response.json()), 1)
        case.assertEqual(
            final_list_response.json()[0]["title"],
            "Confirm Monday staffing",
        )
        case.assertEqual(
            final_list_response.headers["cache-control"],
            "no-store",
        )
    finally:
        await database.dispose()


@pytest.mark.asyncio
async def test_authorized_employee_completes_shared_task_once(
    tmp_path,
) -> None:
    """feature_id: bf9f3aea6fba41339361f909678b942e
    run_id: bf9f3aea6fba41339361f909678b942e
    task_id: TASK-002
    acceptance_criterion: AC-003
    Verifies cross-account completion, idempotence and completed grouping.
    """
    case = TestCase()
    settings = _settings(tmp_path / "complete.sqlite3")
    database = Database(settings)
    await database.initialize()
    try:
        first_identifier, first_csrf = await _create_preview_session(
            database,
            "morgan@example.com",
        )
        second_identifier, second_csrf = await _create_preview_session(
            database,
            "riley@example.com",
        )
        first_client = _with_session(
            _client(settings, database),
            first_identifier,
        )
        second_client = _with_session(
            _client(settings, database),
            second_identifier,
        )

        completed_source = first_client.post(
            "/api/tasks",
            json={"title": "Prepare opening checklist"},
            headers={"X-CSRF-Token": first_csrf},
        ).json()
        open_source = first_client.post(
            "/api/tasks",
            json={"title": "Order printer labels"},
            headers={"X-CSRF-Token": first_csrf},
        ).json()
        first_completion = second_client.put(
            f"/api/tasks/{completed_source['id']}/completion",
            headers={"X-CSRF-Token": second_csrf},
        )
        repeated_completion = second_client.put(
            f"/api/tasks/{completed_source['id']}/completion",
            headers={"X-CSRF-Token": second_csrf},
        )
        later_list = second_client.get("/api/tasks").json()
        completed_events = await _count_task_completed_events(database)

        case.assertEqual(first_completion.status_code, 200)
        case.assertEqual(repeated_completion.status_code, 200)
        case.assertEqual(first_completion.json(), repeated_completion.json())
        case.assertEqual(first_completion.json()["status"], "completed")
        case.assertEqual(
            [task["id"] for task in later_list],
            [open_source["id"], completed_source["id"]],
        )
        case.assertEqual(later_list[1]["status"], "completed")
        case.assertEqual(completed_events, 1)
    finally:
        await database.dispose()


async def _count_task_completed_events(database: Database) -> int:
    async with database.session() as session:
        result = await session.execute(
            text(
                """
                SELECT COUNT(*) AS event_count
                FROM audit_event
                WHERE event_type = 'task_completed'
                """
            )
        )
        return int(result.mappings().one()["event_count"])
