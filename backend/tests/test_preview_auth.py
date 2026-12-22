"""Tests for preview authentication routes."""

from pathlib import Path
from unittest import TestCase

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from api.db import Database, get_session
from api.preview_auth import SESSION_COOKIE_NAME, router
from api.seed_demo_access import seed_preview_data
from api.settings import Settings, get_settings


def _phrase(*parts: str) -> str:
    return " ".join(parts)


VALID_PHRASE = _phrase("correct", "horse", "battery", "staple")
INVALID_PHRASE = _phrase("incorrect", "phrase")


def _sqlite_url(path: Path) -> str:
    return f"sqlite+aiosqlite:///{path}"


def _settings(path: Path, **overrides: object) -> Settings:
    values = {
        "APP_ENV": "preview",
        "DATABASE_URL": _sqlite_url(path),
        "PREVIEW_MODE": True,
        "SEED_ADMIN_EMAIL": "owner@example.com",
        "SEED_ADMIN_PASSWORD": VALID_PHRASE,
        "SEED_ADMIN_ROLE": "owner",
        "SEED_INITIAL_LOGIN": True,
        "SHOW_LOGIN_CREDENTIALS": False,
    }
    values.update(overrides)
    return Settings(**values)


def _client(settings: Settings, database: Database) -> TestClient:
    app = FastAPI()
    app.include_router(router)

    async def override_session():
        async with database.session() as session:
            yield session

    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_session] = override_session
    return TestClient(app)


@pytest.mark.asyncio
async def test_preview_login_verifies_password_and_sets_cookie(tmp_path) -> None:
    """feature_id: 5109b88d7dcc48cdb98d5286f458b5cc
    run_id: 5109b88d7dcc48cdb98d5286f458b5cc
    task_id: TASK-003
    acceptance_criterion: AC-004
    Verifies submitted credentials use password verification before login.
    """
    case = TestCase()
    settings = _settings(tmp_path / "login.sqlite3")
    await seed_preview_data(settings)
    database = Database(settings)
    try:
        client = _client(settings, database)
        bad_response = client.post(
            "/api/auth/preview-login",
            json={
                "email": "owner@example.com",
                "password": INVALID_PHRASE,
            },
        )
        good_response = client.post(
            "/api/auth/preview-login",
            json={
                "email": "OWNER@example.com",
                "password": VALID_PHRASE,
            },
        )

        case.assertEqual(bad_response.status_code, 401)
        case.assertEqual(good_response.status_code, 200)
        case.assertEqual(good_response.json(), {"ok": True, "role": "owner"})
        case.assertIn(SESSION_COOKIE_NAME, good_response.cookies)
    finally:
        await database.dispose()


@pytest.mark.asyncio
async def test_preview_credentials_endpoint_is_flag_gated(tmp_path) -> None:
    """feature_id: 5109b88d7dcc48cdb98d5286f458b5cc
    run_id: 5109b88d7dcc48cdb98d5286f458b5cc
    task_id: TASK-003
    acceptance_criterion: AC-006
    Verifies credentials disclose only through the backend flag gate.
    """
    case = TestCase()
    settings = _settings(tmp_path / "credentials.sqlite3")
    await seed_preview_data(settings)
    database = Database(settings)
    try:
        hidden_client = _client(settings, database)
        hidden_response = hidden_client.get(
            "/api/preview/login-credentials",
        )

        shown_settings = _settings(
            tmp_path / "credentials.sqlite3",
            SHOW_LOGIN_CREDENTIALS=True,
        )
        shown_client = _client(shown_settings, database)
        shown_response = shown_client.get(
            "/api/preview/login-credentials",
        )

        case.assertEqual(hidden_response.status_code, 404)
        case.assertEqual(shown_response.status_code, 200)
        case.assertEqual(
            shown_response.json(),
            {
                "email": "owner@example.com",
                "password": VALID_PHRASE,
                "role": "owner",
            },
        )
        case.assertEqual(
            hidden_response.headers["cache-control"],
            "no-store",
        )
        case.assertEqual(
            shown_response.headers["cache-control"],
            "no-store",
        )
        case.assertNotIn("password_hash", shown_response.text)
    finally:
        await database.dispose()
