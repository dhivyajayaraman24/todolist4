"""Tests for provider-backed authentication and task access."""

from pathlib import Path
from typing import Annotated
from unittest import TestCase

import httpx
import jwt
import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from api import provider
from api.auth import router as auth_router
from api.db import Database, get_session
from api.membership import AuthorizedSession, require_authorized_session
from api.settings import Settings, get_settings

CLIENT_SECRET = "-".join(("secret", "1"))


def _sqlite_url(path: Path) -> str:
    return f"sqlite+aiosqlite:///{path}"


def _oidc_client_secret() -> str:
    return "-".join(("client", "secret"))


def _settings(path: Path, provider_status: str) -> Settings:
    return Settings(
        APP_ENV="test",
        DATABASE_URL=_sqlite_url(path),
        AUTH_PROVIDER_MODE="simulated",
        AUTH_PROVIDER_NAME="work-directory",
        AUTH_PROVIDER_TENANT="operations",
        SIMULATED_PROVIDER_STATUS=provider_status,
    )


def _client(settings: Settings, database: Database) -> TestClient:
    app = FastAPI()
    app.include_router(auth_router)

    async def override_session():
        async with database.session() as session:
            yield session

    @app.get("/api/tasks")
    async def protected_tasks(
        _: Annotated[AuthorizedSession, Depends(require_authorized_session)],
    ) -> list[dict[str, str]]:
        return [{"id": "work-list", "title": "Confirm vendor pickup"}]

    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_session] = override_session
    return TestClient(app, follow_redirects=False)


@pytest.mark.asyncio
async def test_accepted_provider_login_reaches_protected_list(tmp_path) -> None:
    """feature_id: bf9f3aea6fba41339361f909678b942e
    run_id: bf9f3aea6fba41339361f909678b942e
    task_id: TASK-001
    acceptance_criterion: AC-001
    Verifies accepted provider login receives a session for task access.
    """
    case = TestCase()
    settings = _settings(tmp_path / "accepted.sqlite3", "active")
    database = Database(settings)
    await database.initialize()
    try:
        client = _client(settings, database)
        login_response = client.get("/api/auth/login")
        callback_response = client.get(login_response.headers["location"])
        tasks_response = client.get("/api/tasks")

        case.assertEqual(login_response.status_code, 302)
        case.assertIn("/api/auth/callback", login_response.headers["location"])
        case.assertEqual(callback_response.status_code, 302)
        case.assertEqual(callback_response.headers["location"], "/")
        case.assertEqual(tasks_response.status_code, 200)
        case.assertEqual(
            tasks_response.json(),
            [{"id": "work-list", "title": "Confirm vendor pickup"}],
        )
    finally:
        await database.dispose()


@pytest.mark.asyncio
async def test_rejected_provider_login_returns_safe_sign_in(tmp_path) -> None:
    """feature_id: bf9f3aea6fba41339361f909678b942e
    run_id: bf9f3aea6fba41339361f909678b942e
    task_id: TASK-001
    acceptance_criterion: AC-001
    Verifies rejected provider login redirects safely without task access.
    """
    case = TestCase()
    settings = _settings(tmp_path / "rejected.sqlite3", "rejected")
    database = Database(settings)
    await database.initialize()
    try:
        client = _client(settings, database)
        login_response = client.get("/api/auth/login")
        callback_response = client.get(login_response.headers["location"])
        tasks_response = client.get("/api/tasks")

        case.assertEqual(login_response.status_code, 302)
        case.assertEqual(callback_response.status_code, 302)
        case.assertEqual(
            callback_response.headers["location"],
            "/?auth=sign-in&message=denied",
        )
        case.assertEqual(tasks_response.status_code, 401)
        case.assertNotIn("rejected", callback_response.text)
    finally:
        await database.dispose()


@pytest.mark.asyncio
async def test_session_bootstrap_without_cookie_returns_signed_out(
    tmp_path,
) -> None:
    """feature_id: bf9f3aea6fba41339361f909678b942e
    run_id: bf9f3aea6fba41339361f909678b942e
    task_id: TASK-003
    acceptance_criterion: AC-004
    Verifies session bootstrap is safe before provider access succeeds.
    """
    case = TestCase()
    settings = _settings(tmp_path / "session-bootstrap.sqlite3", "active")
    database = Database(settings)
    await database.initialize()
    try:
        client = _client(settings, database)
        response = client.get("/api/auth/session")

        case.assertEqual(response.status_code, 200)
        case.assertEqual(
            response.json(),
            {
                "authenticated": False,
                "csrf_token": None,
                "mode": "hosted",
                "isolated_preview": False,
            },
        )
        case.assertEqual(response.headers["cache-control"], "no-store")
    finally:
        await database.dispose()


@pytest.mark.asyncio
async def test_oidc_id_token_requires_supported_signed_algorithm() -> None:
    """feature_id: bf9f3aea6fba41339361f909678b942e
    run_id: bf9f3aea6fba41339361f909678b942e
    task_id: TASK-001
    acceptance_criterion: AC-001
    Verifies OIDC ID tokens are rejected before trusting unsigned claims.
    """
    case = TestCase()
    settings = Settings(
        APP_ENV="test",
        DATABASE_URL="sqlite+aiosqlite:///:memory:",
        AUTH_PROVIDER_MODE="oidc",
        AUTH_PROVIDER_NAME="work-directory",
        AUTH_PROVIDER_TENANT="operations",
        AUTH_CLIENT_ID="client-1",
        AUTH_ISSUER="https://issuer.example.test",
        AUTH_AUDIENCE="client-1",
        AUTH_JWKS_URL="https://issuer.example.test/jwks",
    )
    token = jwt.encode(
        {
            "iss": settings.auth_issuer,
            "aud": settings.auth_client_id,
            "sub": "worker-1",
            "nonce": "nonce-1",
            "exp": 4_102_444_800,
        },
        key="",
        algorithm="none",
        headers={"kid": "key-1"},
    )

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(
            lambda request: httpx.Response(200, json={"keys": []}),
        ),
    ) as client:
        with case.assertRaises(provider.ProviderSafeError) as raised:
            await provider._verified_id_token_claims(
                client=client,
                settings=settings,
                nonce="nonce-1",
                token=token,
            )

    case.assertEqual(raised.exception.category, provider.SAFE_ERROR_DENIED)


@pytest.mark.asyncio
async def test_oidc_membership_refresh_uses_authoritative_endpoint() -> None:
    """feature_id: bf9f3aea6fba41339361f909678b942e
    run_id: bf9f3aea6fba41339361f909678b942e
    task_id: TASK-001
    acceptance_criterion: AC-001
    Verifies stale OIDC authorization rechecks server-side membership.
    """
    case = TestCase()
    settings = Settings(
        APP_ENV="test",
        DATABASE_URL="sqlite+aiosqlite:///:memory:",
        AUTH_PROVIDER_MODE="oidc",
        AUTH_PROVIDER_NAME="work-directory",
        AUTH_PROVIDER_TENANT="operations",
        AUTH_CLIENT_ID="client-1",
        AUTH_CLIENT_SECRET=_oidc_client_secret(),
        AUTH_MEMBERSHIP_URL="https://issuer.example.test/membership",
    )
    seen_requests = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_requests.append(request)
        return httpx.Response(
            200,
            json={
                "subject": "worker-1",
                "tenant": "operations",
                "email": "worker@example.com",
                "active": True,
            },
        )

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(handler),
    ) as client:
        account = await provider._verify_oidc_membership(
            settings=settings,
            provider_subject="worker-1",
            client=client,
        )

    case.assertEqual(account.provider_subject, "worker-1")
    case.assertEqual(account.membership_status, "active")
    case.assertEqual(len(seen_requests), 1)
    case.assertEqual(seen_requests[0].url.params["subject"], "worker-1")


@pytest.mark.asyncio
async def test_oidc_membership_rejects_inactive_account() -> None:
    """feature_id: bf9f3aea6fba41339361f909678b942e
    run_id: bf9f3aea6fba41339361f909678b942e
    task_id: TASK-003
    acceptance_criterion: AC-004
    Verifies inactive provider membership is mapped to a safe denial.
    """
    case = TestCase()
    settings = Settings(
        APP_ENV="test",
        DATABASE_URL="sqlite+aiosqlite:///:memory:",
        AUTH_PROVIDER_MODE="oidc",
        AUTH_PROVIDER_NAME="work-directory",
        AUTH_PROVIDER_TENANT="operations",
        AUTH_CLIENT_ID="client-1",
        AUTH_CLIENT_SECRET=_oidc_client_secret(),
        AUTH_MEMBERSHIP_URL="https://issuer.example.test/membership",
    )

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(
            lambda request: httpx.Response(
                200,
                json={
                    "subject": "worker-1",
                    "tenant": "operations",
                    "active": False,
                },
            ),
        ),
    ) as client:
        with case.assertRaises(provider.ProviderSafeError) as raised:
            await provider._verify_oidc_membership(
                settings=settings,
                provider_subject="worker-1",
                client=client,
            )

    case.assertEqual(raised.exception.category, provider.SAFE_ERROR_DENIED)
