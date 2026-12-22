"""Tests for opaque server-side session storage."""

from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest import TestCase

import pytest

from api.db import Database
from api.session_store import SessionStore, digest_identifier
from api.settings import Settings

STORED_DIGEST = "stored-" + "hash"
CHANGED_DIGEST = "changed-" + "hash"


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


@pytest.mark.asyncio
async def test_session_store_upserts_and_invalidates(tmp_path) -> None:
    """feature_id: 5109b88d7dcc48cdb98d5286f458b5cc
    run_id: 5109b88d7dcc48cdb98d5286f458b5cc
    task_id: TASK-002
    acceptance_criterion: AC-002
    Verifies account and opaque session records share the configured DB.
    """
    case = TestCase()
    database = await _create_database(tmp_path / "sessions.sqlite3")
    try:
        async with database.transaction() as session:
            store = SessionStore(session)
            account = await store.upsert_preview_account(
                email="operator@example.com",
                password_hash=STORED_DIGEST,
                role="operator",
                initial_login=True,
            )
            same_account = await store.upsert_preview_account(
                email="operator@example.com",
                password_hash=CHANGED_DIGEST,
                role="admin",
                initial_login=False,
            )
            identifier, created = await store.create_session(
                account_id=account.id,
                identity_provenance="preview",
                expires_at=datetime.now(UTC) + timedelta(hours=1),
                provider_name="preview",
                provider_subject=account.email,
                verification_state="verified",
                verification_nonce="nonce",
            )
            loaded = await store.get_session(identifier)
            invalidated = await store.invalidate_session(identifier)
            after_invalidation = await store.get_session(identifier)

        case.assertEqual(account.id, same_account.id)
        case.assertEqual(same_account.password_hash, STORED_DIGEST)
        case.assertNotEqual(identifier, digest_identifier(identifier))
        case.assertEqual(created.account_id, account.id)
        case.assertIsNotNone(loaded)
        case.assertEqual(loaded.identity_provenance, "preview")
        case.assertIs(invalidated, True)
        case.assertIsNone(after_invalidation)
    finally:
        await database.dispose()


@pytest.mark.asyncio
async def test_session_store_ignores_expired_sessions(tmp_path) -> None:
    """feature_id: 5109b88d7dcc48cdb98d5286f458b5cc
    run_id: 5109b88d7dcc48cdb98d5286f458b5cc
    task_id: TASK-002
    acceptance_criterion: AC-002
    Verifies expired opaque sessions are not returned as valid sessions.
    """
    database = await _create_database(tmp_path / "expired.sqlite3")
    try:
        async with database.transaction() as session:
            store = SessionStore(session)
            identifier, _ = await store.create_session(
                identity_provenance="provider",
                expires_at=datetime.now(UTC) - timedelta(minutes=1),
                provider_name="external",
                provider_subject="subject-1",
            )
            loaded = await store.get_session(identifier)

        TestCase().assertIsNone(loaded)
    finally:
        await database.dispose()


@pytest.mark.asyncio
async def test_auth_flow_state_is_consumed_once(tmp_path) -> None:
    """feature_id: bf9f3aea6fba41339361f909678b942e
    run_id: bf9f3aea6fba41339361f909678b942e
    task_id: TASK-001
    acceptance_criterion: AC-001
    Verifies provider callback state cannot be replayed after consumption.
    """
    case = TestCase()
    database = await _create_database(tmp_path / "auth-flow.sqlite3")
    try:
        async with database.transaction() as session:
            store = SessionStore(session)
            await store.create_auth_flow_state(
                state="state-1",
                nonce="nonce-1",
                code_verifier="verifier-1",
                return_path="/",
                expires_at=datetime.now(UTC) + timedelta(minutes=10),
            )
            first = await store.consume_auth_flow_state("state-1")
            second = await store.consume_auth_flow_state("state-1")

        case.assertIsNotNone(first)
        case.assertEqual(first.nonce, "nonce-1")
        case.assertIsNone(second)
    finally:
        await database.dispose()
