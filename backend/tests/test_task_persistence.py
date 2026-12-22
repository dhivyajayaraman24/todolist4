"""Persistence workflow tests for shared tasks and preview seed data."""

import asyncio
import os
import re
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from unittest import TestCase
from uuid import uuid4

import httpx
import pytest
from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import create_async_engine

from api.auth import router as auth_router
from api.db import Database, get_session
from api.main import (
    http_exception_handler,
    sqlalchemy_exception_handler,
    validation_exception_handler,
)
from api.preview_auth import SESSION_COOKIE_NAME
from api.preview_auth import router as preview_router
from api.seed_demo_access import seed_preview_data
from api.session_store import SessionStore
from api.settings import Settings, get_settings
from api.tasks import router as tasks_router

VALID_PHRASE = "correct horse battery staple"
UNUSED_HASH = "persistence-test-hash"
POSTGRES_ENV_NAMES = ("TASK005_POSTGRES_DATABASE_URL", "TEST_DATABASE_URL")


def _settings(database_url: str, **overrides: object) -> Settings:
    values = {
        "APP_ENV": "preview",
        "DATABASE_URL": database_url,
        "PREVIEW_MODE": True,
        "SEED_ADMIN_EMAIL": "owner@example.com",
        "SEED_ADMIN_PASSWORD": VALID_PHRASE,
        "SEED_ADMIN_ROLE": "owner",
        "SEED_INITIAL_LOGIN": True,
        "SHOW_LOGIN_CREDENTIALS": False,
    }
    values.update(overrides)
    return Settings(**values)


@asynccontextmanager
async def _postgres_settings() -> AsyncIterator[Settings]:
    raw_url = next(
        (
            os.environ[name]
            for name in POSTGRES_ENV_NAMES
            if os.environ.get(name)
        ),
        None,
    )
    if raw_url is None:
        pytest.skip(
            "Set TASK005_POSTGRES_DATABASE_URL or TEST_DATABASE_URL for "
            "isolated PostgreSQL persistence verification."
        )

    base_settings = Settings(APP_ENV="preview", DATABASE_URL=raw_url)
    source_url = make_url(base_settings.sqlalchemy_database_url)
    if not source_url.drivername.startswith("postgresql"):
        pytest.skip("Persistence workflow verification requires PostgreSQL.")

    database_name = _isolated_database_name(source_url.database)
    admin_url = source_url.set(database="postgres")
    test_url = source_url.set(database=database_name)
    admin_url_text = admin_url.render_as_string(hide_password=False)
    test_url_text = test_url.render_as_string(hide_password=False)

    await _create_database(admin_url_text, database_name)
    try:
        yield _settings(test_url_text)
    finally:
        await _drop_database(admin_url_text, database_name)


def _isolated_database_name(source_name: str | None) -> str:
    prefix = re.sub(r"[^a-zA-Z0-9_]", "_", source_name or "simpletodo")
    return f"{prefix}_task005_{uuid4().hex[:12]}"


async def _create_database(admin_url: str, database_name: str) -> None:
    admin_engine = create_async_engine(admin_url, isolation_level="AUTOCOMMIT")
    try:
        async with admin_engine.connect() as connection:
            await connection.execute(text(f'CREATE DATABASE "{database_name}"'))
    except SQLAlchemyError as exc:
        pytest.skip(
            "Unable to create isolated PostgreSQL database: "
            f"{exc.__class__.__name__}."
        )
    finally:
        await admin_engine.dispose()


async def _drop_database(admin_url: str, database_name: str) -> None:
    admin_engine = create_async_engine(admin_url, isolation_level="AUTOCOMMIT")
    try:
        async with admin_engine.connect() as connection:
            await connection.execute(
                text(
                    """
                    SELECT pg_terminate_backend(pid)
                    FROM pg_stat_activity
                    WHERE datname = :database_name
                        AND pid <> pg_backend_pid()
                    """
                ),
                {"database_name": database_name},
            )
            await connection.execute(text(f'DROP DATABASE "{database_name}"'))
    finally:
        await admin_engine.dispose()


@asynccontextmanager
async def _client(
    settings: Settings,
    database: Database,
) -> AsyncIterator[httpx.AsyncClient]:
    app = FastAPI()
    app.include_router(auth_router)
    app.include_router(preview_router)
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


async def _preview_session(
    database: Database,
    email: str,
) -> tuple[str, str]:
    async with database.transaction() as session:
        store = SessionStore(session)
        account = await store.upsert_preview_account(
            email=email,
            password_hash=UNUSED_HASH,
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


async def _count_completed_events(database: Database) -> int:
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


@pytest.mark.asyncio
async def test_independent_users_share_committed_task_state() -> None:
    """feature_id: bf9f3aea6fba41339361f909678b942e
    run_id: bf9f3aea6fba41339361f909678b942e
    task_id: TASK-005
    acceptance_criterion: AC-009
    Verifies separate users list and complete the same committed collection.
    """
    case = TestCase()
    async with _postgres_settings() as settings:
        database = Database(settings)
        await database.initialize()
        try:
            first_id, first_csrf = await _preview_session(
                database,
                "first@example.com",
            )
            second_id, second_csrf = await _preview_session(
                database,
                "second@example.com",
            )
            async with (
                _client(settings, database) as first_client,
                _client(settings, database) as second_client,
            ):
                first_client.cookies.set(SESSION_COOKIE_NAME, first_id)
                second_client.cookies.set(SESSION_COOKIE_NAME, second_id)

                created_response = await first_client.post(
                    "/api/tasks",
                    json={"title": "Confirm weekend delivery window"},
                    headers={"X-CSRF-Token": first_csrf},
                )
                created = created_response.json()
                second_list = await second_client.get("/api/tasks")
                completions = await asyncio.gather(
                    second_client.put(
                        f"/api/tasks/{created['id']}/completion",
                        headers={"X-CSRF-Token": second_csrf},
                    ),
                    first_client.put(
                        f"/api/tasks/{created['id']}/completion",
                        headers={"X-CSRF-Token": first_csrf},
                    ),
                )
                first_list = await first_client.get("/api/tasks")

            case.assertEqual(second_list.status_code, 200)
            case.assertEqual(second_list.json()[0]["id"], created["id"])
            for response in completions:
                case.assertEqual(response.status_code, 200)
            case.assertEqual(completions[0].json(), completions[1].json())
            case.assertEqual(first_list.json()[0]["status"], "completed")
            case.assertEqual(await _count_completed_events(database), 1)
        finally:
            await database.dispose()


@pytest.mark.asyncio
async def test_preview_seed_login_lists_adds_and_completes_tasks() -> None:
    """feature_id: bf9f3aea6fba41339361f909678b942e
    run_id: bf9f3aea6fba41339361f909678b942e
    task_id: TASK-005
    acceptance_criterion: AC-009
    Verifies seeded preview access can login, list, add and complete work.
    """
    case = TestCase()
    async with _postgres_settings() as settings:
        result = await seed_preview_data(settings)
        database = Database(settings)
        try:
            async with _client(settings, database) as client:
                login = await client.post(
                    "/api/auth/preview-login",
                    json={
                        "email": "owner@example.com",
                        "password": VALID_PHRASE,
                    },
                )
                session_response = await client.get("/api/auth/session")
                csrf_token = session_response.json()["csrf_token"]
                seeded_list = await client.get("/api/tasks")
                created = await client.post(
                    "/api/tasks",
                    json={"title": "Review lunch rush staffing"},
                    headers={"X-CSRF-Token": csrf_token},
                )
                completed = await client.put(
                    f"/api/tasks/{created.json()['id']}/completion",
                    headers={"X-CSRF-Token": csrf_token},
                )
                final_list = await client.get("/api/tasks")

            case.assertEqual(result.tasks_seeded, 5)
            case.assertEqual(login.status_code, 200)
            case.assertEqual(session_response.status_code, 200)
            case.assertTrue(session_response.json()["authenticated"])
            case.assertEqual(seeded_list.status_code, 200)
            case.assertGreaterEqual(len(seeded_list.json()), 5)
            case.assertEqual(created.status_code, 201)
            case.assertEqual(completed.status_code, 200)
            case.assertIn(
                {
                    "id": created.json()["id"],
                    "title": "Review lunch rush staffing",
                    "status": "completed",
                },
                final_list.json(),
            )
            case.assertNotIn(VALID_PHRASE, session_response.text)
            case.assertNotIn(VALID_PHRASE, final_list.text)
        finally:
            await database.dispose()
