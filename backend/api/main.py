"""FastAPI entrypoint for the BuildIQ preview backend."""

import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth import router as auth_router
from api.db import get_session, initialize_database
from api.preview_auth import router as preview_router
from api.settings import get_settings
from api.tasks import SafeErrorResponse
from api.tasks import router as tasks_router
from api.telemetry import (
    TelemetryMiddleware,
    record_backup_health,
    record_db_health,
)


class HealthResponse(BaseModel):
    """Health check response body."""

    status: str


SessionDependency = Annotated[AsyncSession, Depends(get_session)]


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Initialize shared backend resources during application startup."""
    await initialize_database()
    yield


app = FastAPI(title="Shared To-Do List API", lifespan=lifespan)
app.add_middleware(TelemetryMiddleware)

app.include_router(auth_router)
if get_settings().preview_mode:
    app.include_router(preview_router)
app.include_router(tasks_router)


@app.exception_handler(HTTPException)
async def http_exception_handler(
    _: Request,
    exc: HTTPException,
) -> JSONResponse:
    """Return all handled HTTP failures with a stable safe body."""
    detail = exc.detail
    if isinstance(detail, dict):
        code = str(detail.get("code", "request_failed"))
        message = str(detail.get("message", "Request failed."))
    else:
        code, message = _safe_error_for_status(exc.status_code)
    headers = dict(exc.headers or {})
    headers["Cache-Control"] = "no-store"
    return JSONResponse(
        status_code=exc.status_code,
        content=SafeErrorResponse(code=code, message=message).model_dump(),
        headers=headers,
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(
    _: Request,
    __: RequestValidationError,
) -> JSONResponse:
    """Hide framework validation internals from API callers."""
    return _safe_json_error(
        status.HTTP_422_UNPROCESSABLE_ENTITY,
        "invalid_request",
        "Request is invalid.",
    )


@app.exception_handler(SQLAlchemyError)
async def sqlalchemy_exception_handler(
    _: Request,
    __: SQLAlchemyError,
) -> JSONResponse:
    """Translate storage failures into a safe temporary-unavailable error."""
    return _safe_json_error(
        status.HTTP_503_SERVICE_UNAVAILABLE,
        "store_unavailable",
        "The service is temporarily unavailable.",
    )


@app.get(
    "/api/health",
    response_model=HealthResponse,
    summary="Health check",
)
async def health_check(session: SessionDependency) -> HealthResponse:
    """Return service health for preview smoke checks."""
    start = time.perf_counter()
    try:
        await session.execute(text("SELECT 1"))
    except SQLAlchemyError:
        record_db_health(
            "unreachable",
            round((time.perf_counter() - start) * 1000, 3),
        )
        raise
    record_db_health(
        "reachable",
        round((time.perf_counter() - start) * 1000, 3),
    )
    record_backup_health(get_settings().backup_health_status)
    return HealthResponse(status="ok")


def _safe_json_error(
    status_code: int,
    code: str,
    message: str,
) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content=SafeErrorResponse(code=code, message=message).model_dump(),
        headers={"Cache-Control": "no-store"},
    )


def _safe_error_for_status(status_code: int) -> tuple[str, str]:
    if status_code == status.HTTP_401_UNAUTHORIZED:
        return "not_authenticated", "Authentication is required."
    if status_code == status.HTTP_403_FORBIDDEN:
        return "access_denied", "Access is denied."
    if status_code == status.HTTP_404_NOT_FOUND:
        return "not_found", "Resource was not found."
    if status_code == status.HTTP_503_SERVICE_UNAVAILABLE:
        return "service_unavailable", "The service is temporarily unavailable."
    return "request_failed", "Request failed."
