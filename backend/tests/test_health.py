"""Tests for the preview health endpoint."""

from unittest import TestCase

from fastapi.testclient import TestClient

from api.main import app


def test_health_check_returns_ok() -> None:
    """feature_id: 5109b88d7dcc48cdb98d5286f458b5cc
    run_id: 5109b88d7dcc48cdb98d5286f458b5cc
    task_id: TASK-001
    acceptance_criterion: AC-001
    Verifies the preview health endpoint returns the required 200 JSON body.
    """
    client = TestClient(app)

    response = client.get("/api/health")

    case = TestCase()
    case.assertEqual(response.status_code, 200)
    case.assertEqual(response.json(), {"status": "ok"})
