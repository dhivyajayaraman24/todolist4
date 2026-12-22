"""Tests for shared database settings policy."""

from unittest import TestCase

from api.settings import Settings


def test_database_url_requires_explicit_environment() -> None:
    """feature_id: 5109b88d7dcc48cdb98d5286f458b5cc
    run_id: 5109b88d7dcc48cdb98d5286f458b5cc
    task_id: TASK-002
    acceptance_criterion: AC-002
    Verifies configured databases cannot skip environment policy.
    """
    case = TestCase()
    settings = Settings(DATABASE_URL="sqlite:///tmp/simpletodo.sqlite3")

    with case.assertRaises(ValueError):
        _ = settings.sqlalchemy_database_url


def test_hosted_environment_requires_postgresql_tls() -> None:
    """feature_id: 5109b88d7dcc48cdb98d5286f458b5cc
    run_id: 5109b88d7dcc48cdb98d5286f458b5cc
    task_id: TASK-002
    acceptance_criterion: AC-002
    Verifies hosted database policy rejects non-TLS PostgreSQL URLs.
    """
    case = TestCase()
    settings = Settings(
        APP_ENV="production",
        DATABASE_URL="postgresql://user:pass@example.com/simpletodo",
    )

    with case.assertRaises(ValueError):
        _ = settings.sqlalchemy_database_url


def test_hosted_environment_accepts_postgresql_tls() -> None:
    """feature_id: 5109b88d7dcc48cdb98d5286f458b5cc
    run_id: 5109b88d7dcc48cdb98d5286f458b5cc
    task_id: TASK-002
    acceptance_criterion: AC-002
    Verifies hosted database policy accepts managed PostgreSQL with TLS.
    """
    settings = Settings(
        APP_ENV="production",
        DATABASE_URL=(
            "postgresql://user:pass@example.com/simpletodo?sslmode=require"
        ),
    )

    TestCase().assertEqual(
        settings.sqlalchemy_database_url,
        "postgresql+asyncpg://user:pass@example.com/simpletodo"
        "?sslmode=require",
    )
