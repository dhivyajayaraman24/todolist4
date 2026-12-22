"""Safe structured telemetry helpers for hosted operations."""

from __future__ import annotations

import json
import logging
import re
import time
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any
from uuid import uuid4

from fastapi import Request
from starlette.types import ASGIApp

REQUEST_ID_HEADER = "X-Request-ID"
_REQUEST_ID_PATTERN = re.compile(r"^[A-Za-z0-9_.:-]{1,64}$")
_TASK_COMPLETION_PATTERN = re.compile(
    r"^/api/tasks/[0-9A-Fa-f-]{36}/completion$",
)
_current_request_id: ContextVar[str | None] = ContextVar(
    "current_request_id",
    default=None,
)
_logger = logging.getLogger("simpletodo.telemetry")


class TelemetryMiddleware:
    """Record request operation metrics without user or task identifiers."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(
        self,
        scope: dict[str, Any],
        receive: Any,
        send: Any,
    ) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request = Request(scope, receive=receive)
        request_id = request_id_from_headers(request.headers)
        token = _current_request_id.set(request_id)
        start = time.perf_counter()
        status_code = 500
        recorded = False

        async def send_with_metrics(message: dict[str, Any]) -> None:
            nonlocal recorded, status_code
            if message["type"] == "http.response.start":
                status_code = int(message["status"])
                headers = message.setdefault("headers", [])
                headers.append(
                    (
                        REQUEST_ID_HEADER.lower().encode("ascii"),
                        request_id.encode("ascii"),
                    )
                )
            if message["type"] == "http.response.body" and not recorded:
                recorded = True
                record_http_operation(
                    method=str(scope.get("method", "")),
                    path=str(scope.get("path", "")),
                    status_code=status_code,
                    latency_ms=_elapsed_ms(start),
                )
            await send(message)

        try:
            await self.app(scope, receive, send_with_metrics)
        except Exception:
            if not recorded:
                record_http_operation(
                    method=str(scope.get("method", "")),
                    path=str(scope.get("path", "")),
                    status_code=status_code,
                    latency_ms=_elapsed_ms(start),
                )
            raise
        finally:
            _current_request_id.reset(token)


@contextmanager
def provider_check(check_name: str, provider_name: str) -> Iterator[None]:
    """Measure provider checks using only provider-level labels."""
    start = time.perf_counter()
    try:
        yield
    except Exception as exc:
        outcome = str(getattr(exc, "category", "error"))
        _record_provider_check(check_name, provider_name, outcome, start)
        raise
    else:
        _record_provider_check(check_name, provider_name, "success", start)


def current_request_id() -> str | None:
    """Return the active request correlation ID for restricted logs."""
    return _current_request_id.get()


def request_id_from_headers(headers: Any) -> str:
    """Return a safe inbound request ID or create a fresh one."""
    value = headers.get(REQUEST_ID_HEADER)
    if isinstance(value, str) and _REQUEST_ID_PATTERN.fullmatch(value):
        return value
    return str(uuid4())


def record_http_operation(
    *,
    method: str,
    path: str,
    status_code: int,
    latency_ms: float,
) -> None:
    """Record operation volume, latency and error metrics."""
    operation = _operation_name(method, path)
    labels = {
        "operation": operation,
        "status_class": f"{status_code // 100}xx",
        "outcome": _outcome(status_code),
    }
    record_metric("http.operation.count", 1, "count", labels)
    record_metric("http.operation.latency", latency_ms, "ms", labels)
    if status_code >= 400:
        record_metric("http.operation.error", 1, "count", labels)


def record_db_health(status: str, latency_ms: float) -> None:
    """Record database health without connection details."""
    labels = {"component": "database", "status": _safe_label(status)}
    record_metric("health.database", 1, "count", labels)
    record_metric("health.database.latency", latency_ms, "ms", labels)


def record_backup_health(status: str) -> None:
    """Record backup health as supplied by the hosted environment."""
    labels = {"component": "backup", "status": _safe_label(status)}
    record_metric("health.backup", 1, "count", labels)


def record_list_growth(open_count: int, completed_count: int) -> None:
    """Record aggregate task-list size and state counts."""
    total = open_count + completed_count
    record_metric("task_list.size", total, "count", {"status": "all"})
    record_metric("task_list.size", open_count, "count", {"status": "open"})
    record_metric(
        "task_list.size",
        completed_count,
        "count",
        {"status": "completed"},
    )


def record_metric(
    name: str,
    value: float,
    unit: str,
    labels: dict[str, str],
) -> None:
    """Emit one sanitized metric event for collection by the host."""
    payload = {
        "event": "metric",
        "name": _safe_label(name),
        "value": value,
        "unit": _safe_label(unit),
        "labels": {
            _safe_label(key): _safe_label(label_value)
            for key, label_value in labels.items()
        },
        "request_id": current_request_id(),
    }
    _logger.info(json.dumps(payload, sort_keys=True))


def _record_provider_check(
    check_name: str,
    provider_name: str,
    outcome: str,
    start: float,
) -> None:
    labels = {
        "check": _safe_label(check_name),
        "provider": _safe_label(provider_name),
        "outcome": _safe_label(outcome),
    }
    record_metric("provider.check.count", 1, "count", labels)
    record_metric(
        "provider.check.latency",
        _elapsed_ms(start),
        "ms",
        labels,
    )


def _operation_name(method: str, path: str) -> str:
    normalized_method = method.upper()
    if normalized_method == "GET" and path == "/api/tasks":
        return "task_list"
    if normalized_method == "POST" and path == "/api/tasks":
        return "task_add"
    if normalized_method == "PUT" and _TASK_COMPLETION_PATTERN.fullmatch(path):
        return "task_complete"
    if normalized_method == "GET" and path.startswith("/api/auth/"):
        return "auth_provider"
    if normalized_method == "POST" and path.startswith("/api/auth/"):
        return "auth_session"
    if normalized_method == "GET" and path == "/api/health":
        return "health"
    return "other"


def _outcome(status_code: int) -> str:
    if status_code >= 500:
        return "error"
    if status_code >= 400:
        return "rejected"
    return "success"


def _elapsed_ms(start: float) -> float:
    return round((time.perf_counter() - start) * 1000, 3)


def _safe_label(value: str) -> str:
    safe = re.sub(r"[^A-Za-z0-9_.:-]", "_", value.strip().lower())
    return safe[:80] or "unknown"
