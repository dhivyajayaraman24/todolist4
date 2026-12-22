"""Defensive tests for task access and identity enforcement."""

from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest import TestCase

import httpx
import pytest
from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from api import membership, provider
from api.auth import router as auth_router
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

UNUSED_HASH = "access-test-hash"


def _sqlite_url(path: Path) -> str:
    return f"sqlite+aiosqlite:///{path}"


def _settings(path: Path, *, preview: bool = True) -> Settings:
    return Settings(
        APP_ENV="preview" if preview else "test",
        DATABASE_URL=_sqlite_url(path),
        PREVIEW_MODE=preview,
        AUTH_PROVIDER_MODE="simulated",
        AUTH_PROVIDER_NAME="work-directory",
        AUTH_PROVIDER_TENANT="operations",
    )


@asynccontextmanager
async def _client(
    settings: Settings,
    database: Database,
    overrides: dict[Callable[..., object], Callable[..., object]] | None = None,
) -> AsyncIterator[httpx.AsyncClient]:
    app = FastAPI()
    app.include_router(auth_router)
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
    if overrides:
        app.dependency_overrides.update(overrides)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(
        transport=transport,
        base_url="http://testserver",
        follow_redirects=False,
    ) as client:
        yield client


async def _preview_session(database: Database) -> tuple[str, str]:
    async with database.transaction() as session:
        store = SessionStore(session)
        account = await store.upsert_preview_account(
            email="access@example.com",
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


async def _provider_session(
    database: Database,
    *,
    subject: str = "worker-1",
    verified_at: datetime | None = None,
    inactive_at: datetime | None = None,
) -> tuple[str, str]:
    verified = verified_at or datetime.now(UTC)
    async with database.transaction() as session:
        store = SessionStore(session)
        identity = await store.upsert_provider_identity(
            provider_name="work-directory",
            provider_subject=subject,
            tenant_id="operations",
            email=f"{subject}@example.com",
            membership_status="active",
            verified_at=verified,
        )
        if inactive_at is not None:
            identity = await store.upsert_provider_identity(
                provider_name="work-directory",
                provider_subject=subject,
                tenant_id="operations",
                email=f"{subject}@example.com",
                membership_status="inactive",
                verified_at=inactive_at,
            )
        identifier, _ = await store.create_session(
            provider_identity_id=identity.id,
            identity_provenance="provider",
            expires_at=datetime.now(UTC) + timedelta(hours=1),
            provider_name="work-directory",
            provider_subject=subject,
            verification_state="verified",
        )
        csrf_token = await store.issue_csrf_token(identifier)
    return identifier, csrf_token


async def _count_tasks(database: Database) -> int:
    async with database.session() as session:
        result = await session.execute(
            text("SELECT COUNT(*) AS task_count FROM task")
        )
        return int(result.mappings().one()["task_count"])


async def _audit_rows(database: Database) -> list[dict[str, object]]:
    async with database.session() as session:
        result = await session.execute(
            text(
                """
                SELECT event_type, reason, task_id, metadata
                FROM audit_event
                ORDER BY occurred_at, id
                """
            )
        )
        return [dict(row) for row in result.mappings().all()]


@pytest.mark.asyncio
async def test_direct_task_calls_deny_signed_out_invalid_and_hosted_preview(
    tmp_path,
) -> None:
    """feature_id: bf9f3aea6fba41339361f909678b942e
    run_id: bf9f3aea6fba41339361f909678b942e
    task_id: TASK-005
    acceptance_criterion: AC-009
    Verifies direct list/create/complete calls deny invalid sessions first.
    """
    case = TestCase()
    settings = _settings(tmp_path / "denied-direct.sqlite3", preview=True)
    database = Database(settings)
    await database.initialize()
    try:
        async with _client(settings, database) as client:
            signed_out_list = await client.get("/api/tasks")
            signed_out_create = await client.post(
                "/api/tasks",
                json={"title": "Should not persist"},
            )
            signed_out_complete = await client.put(
                "/api/tasks/not-a-uuid/completion",
            )
            client.cookies.set(SESSION_COOKIE_NAME, "invalid-session")
            invalid_session = await client.get("/api/tasks")

        identifier, csrf_token = await _preview_session(database)
        hosted_settings = _settings(
            tmp_path / "denied-direct.sqlite3",
            preview=False,
        )
        async with _client(hosted_settings, database) as hosted_client:
            hosted_client.cookies.set(SESSION_COOKIE_NAME, identifier)
            hosted_preview = await hosted_client.post(
                "/api/tasks",
                json={"title": "Should not persist either"},
                headers={"X-CSRF-Token": csrf_token},
            )

        case.assertEqual(signed_out_list.status_code, 401)
        case.assertEqual(signed_out_create.status_code, 401)
        case.assertEqual(signed_out_complete.status_code, 401)
        case.assertNotEqual(signed_out_complete.status_code, 422)
        case.assertEqual(invalid_session.status_code, 401)
        case.assertEqual(hosted_preview.status_code, 403)
        case.assertEqual(await _count_tasks(database), 0)
    finally:
        await database.dispose()


@pytest.mark.asyncio
async def test_csrf_rejection_and_inactive_identity_do_not_mutate_tasks(
    tmp_path,
) -> None:
    """feature_id: bf9f3aea6fba41339361f909678b942e
    run_id: bf9f3aea6fba41339361f909678b942e
    task_id: TASK-005
    acceptance_criterion: AC-009
    Verifies anti-forgery and recognized inactive identities block writes.
    """
    case = TestCase()
    settings = _settings(tmp_path / "csrf-inactive.sqlite3", preview=True)
    database = Database(settings)
    await database.initialize()
    try:
        preview_identifier, csrf_token = await _preview_session(database)
        async with _client(settings, database) as preview_client:
            preview_client.cookies.set(SESSION_COOKIE_NAME, preview_identifier)
            task_response = await preview_client.post(
                "/api/tasks",
                json={"title": "Verify lockup checklist"},
                headers={"X-CSRF-Token": csrf_token},
            )
            task = task_response.json()

            missing_csrf = await preview_client.post(
                "/api/tasks",
                json={"title": "No token title"},
            )
            bad_csrf = await preview_client.put(
                f"/api/tasks/{task['id']}/completion",
                headers={"X-CSRF-Token": "wrong-token"},
            )

        inactive_identifier, inactive_csrf = await _provider_session(
            database,
            subject="inactive-worker",
            inactive_at=datetime.now(UTC),
        )
        hosted_settings = _settings(
            tmp_path / "csrf-inactive.sqlite3",
            preview=False,
        )
        async with _client(hosted_settings, database) as hosted_client:
            hosted_client.cookies.set(SESSION_COOKIE_NAME, inactive_identifier)
            inactive_create = await hosted_client.post(
                "/api/tasks",
                json={"title": "Inactive write"},
                headers={"X-CSRF-Token": inactive_csrf},
            )

        inactive_identifier, inactive_csrf = await _provider_session(
            database,
            subject="inactive-worker",
            inactive_at=datetime.now(UTC),
        )
        async with _client(hosted_settings, database) as hosted_client:
            hosted_client.cookies.set(SESSION_COOKIE_NAME, inactive_identifier)
            inactive_complete = await hosted_client.put(
                f"/api/tasks/{task['id']}/completion",
                headers={"X-CSRF-Token": inactive_csrf},
            )
        async with _client(settings, database) as preview_client:
            preview_client.cookies.set(SESSION_COOKIE_NAME, preview_identifier)
            tasks_after = (await preview_client.get("/api/tasks")).json()
        audit_rows = await _audit_rows(database)

        case.assertEqual(missing_csrf.status_code, 403)
        case.assertEqual(bad_csrf.status_code, 403)
        case.assertEqual(inactive_create.status_code, 403)
        case.assertEqual(inactive_complete.status_code, 403)
        case.assertEqual(len(tasks_after), 1)
        case.assertEqual(tasks_after[0]["status"], "open")
        case.assertFalse(
            any(row["metadata"] for row in audit_rows),
            "Telemetry must not include task content or credentials.",
        )
        case.assertFalse(
            any(
                row["task_id"]
                for row in audit_rows
                if row["reason"] != "committed"
            )
        )
    finally:
        await database.dispose()


@pytest.mark.asyncio
async def test_provider_evidence_window_and_fail_closed_membership(
    tmp_path,
) -> None:
    """feature_id: bf9f3aea6fba41339361f909678b942e
    run_id: bf9f3aea6fba41339361f909678b942e
    task_id: TASK-005
    acceptance_criterion: AC-009
    Verifies the five-minute evidence seam and failed checks deny access.
    """
    case = TestCase()
    fixed_now = datetime(2026, 12, 22, 12, 0, tzinfo=UTC)
    case.assertTrue(
        membership._positive_evidence_is_fresh(
            fixed_now - timedelta(minutes=4, seconds=59),
            fixed_now,
        )
    )
    case.assertTrue(
        membership._positive_evidence_is_fresh(
            fixed_now - timedelta(minutes=5),
            fixed_now,
        )
    )
    case.assertFalse(
        membership._positive_evidence_is_fresh(
            fixed_now - timedelta(minutes=5, seconds=1),
            fixed_now,
        )
    )
    case.assertFalse(membership._positive_evidence_is_fresh(None, fixed_now))

    settings = _settings(tmp_path / "fail-closed.sqlite3", preview=False)
    database = Database(settings)
    await database.initialize()
    try:
        identifier, csrf_token = await _provider_session(
            database,
            verified_at=fixed_now - timedelta(minutes=6),
        )
        async def fail_membership(**_: object) -> provider.ProviderAccount:
            raise provider.ProviderSafeError(provider.SAFE_ERROR_UNAVAILABLE)

        overrides = {
            membership.get_current_time: lambda: fixed_now,
            membership.get_provider_membership_verifier: lambda: fail_membership,
        }
        async with _client(settings, database, overrides) as client:
            client.cookies.set(SESSION_COOKIE_NAME, identifier)
            response = await client.post(
                "/api/tasks",
                json={"title": "Should not pass stale membership"},
                headers={"X-CSRF-Token": csrf_token},
            )

        case.assertEqual(response.status_code, 503)
        case.assertEqual(await _count_tasks(database), 0)
    finally:
        await database.dispose()


@pytest.mark.asyncio
async def test_callback_uses_safe_redirect_for_untrusted_return_path(
    tmp_path,
) -> None:
    """feature_id: bf9f3aea6fba41339361f909678b942e
    run_id: bf9f3aea6fba41339361f909678b942e
    task_id: TASK-005
    acceptance_criterion: AC-009
    Verifies provider callback never redirects to an unsafe stored path.
    """
    case = TestCase()
    settings = _settings(tmp_path / "callback.sqlite3", preview=False)
    database = Database(settings)
    await database.initialize()
    try:
        async with database.transaction() as session:
            await SessionStore(session).create_auth_flow_state(
                state="callback-state",
                nonce="callback-nonce",
                code_verifier="callback-verifier",
                return_path="https://evil.example.test/steal",
                expires_at=datetime.now(UTC) + timedelta(minutes=10),
            )

        async with _client(settings, database) as client:
            response = await client.get(
                "/api/auth/callback?code=simulated-active&state=callback-state"
            )

        case.assertEqual(response.status_code, 302)
        case.assertEqual(response.headers["location"], "/?auth=sign-in")
        case.assertNotIn("evil.example.test", response.headers["location"])
    finally:
        await database.dispose()
