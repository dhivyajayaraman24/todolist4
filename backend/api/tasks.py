"""Task API routes for the shared to-do list."""

from __future__ import annotations

import json
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from api.audit import (
    AUDIT_TASK_COMPLETED,
    AUDIT_TASK_CREATED,
    AuditRepository,
)
from api.db import get_session
from api.membership import (
    AuthorizedSession,
    require_authorized_session,
    require_csrf_token,
)
from api.tasks_repository import TaskRecord, TasksRepository
from api.telemetry import record_list_growth

router = APIRouter()
SessionDependency = Annotated[AsyncSession, Depends(get_session)]
AuthorizedSessionDependency = Annotated[
    AuthorizedSession,
    Depends(require_authorized_session),
]
CsrfDependency = Annotated[None, Depends(require_csrf_token)]


class SafeErrorResponse(BaseModel):
    """Stable error response that never echoes submitted content."""

    code: str
    message: str


class TaskResponse(BaseModel):
    """Task response returned to every authorized account."""

    id: str
    title: str
    status: str


@router.get(
    "/api/tasks",
    response_model=list[TaskResponse],
    responses={
        401: {"model": SafeErrorResponse},
        403: {"model": SafeErrorResponse},
        503: {"model": SafeErrorResponse},
    },
    summary="List tasks",
)
async def list_tasks(
    response: Response,
    _auth_session: AuthorizedSessionDependency,
    session: SessionDependency,
) -> list[TaskResponse]:
    """Return all shared tasks with open items before completed items."""
    response.headers["Cache-Control"] = "no-store"
    repository = TasksRepository(session)
    tasks = await repository.list_tasks()
    record_list_growth(
        open_count=sum(1 for task in tasks if task.status == "open"),
        completed_count=sum(
            1 for task in tasks if task.status == "completed"
        ),
    )
    return [_task_response(task) for task in tasks]


@router.post(
    "/api/tasks",
    response_model=TaskResponse,
    status_code=status.HTTP_201_CREATED,
    responses={
        401: {"model": SafeErrorResponse},
        403: {"model": SafeErrorResponse},
        422: {"model": SafeErrorResponse},
        503: {"model": SafeErrorResponse},
    },
    summary="Create task",
)
async def create_task(
    response: Response,
    auth_session: AuthorizedSessionDependency,
    __: CsrfDependency,
    request: Request,
    session: SessionDependency,
) -> TaskResponse:
    """Create an open task after access and anti-forgery checks pass."""
    response.headers["Cache-Control"] = "no-store"
    title = await _read_create_title(request)
    repository = TasksRepository(session)
    audit = AuditRepository(session)
    try:
        task = await repository.create_task(title)
        await audit.record_event(
            event_type=AUDIT_TASK_CREATED,
            reason="committed",
            account_id=auth_session.record.account_id,
            provider_identity_id=auth_session.record.provider_identity_id,
            task_id=task.id,
        )
        await session.commit()
    except SQLAlchemyError as exc:
        await session.rollback()
        raise _safe_exception(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "store_unavailable",
            "The task list is temporarily unavailable.",
        ) from exc
    return _task_response(task)


@router.put(
    "/api/tasks/{task_id}/completion",
    response_model=TaskResponse,
    responses={
        401: {"model": SafeErrorResponse},
        403: {"model": SafeErrorResponse},
        404: {"model": SafeErrorResponse},
        422: {"model": SafeErrorResponse},
        503: {"model": SafeErrorResponse},
    },
    summary="Complete task",
)
async def complete_task(
    task_id: str,
    response: Response,
    auth_session: AuthorizedSessionDependency,
    __: CsrfDependency,
    request: Request,
    session: SessionDependency,
) -> TaskResponse:
    """Atomically transition a shared task from open to completed."""
    response.headers["Cache-Control"] = "no-store"
    await _ensure_empty_body(request)
    normalized_task_id = _parse_uuid_path(task_id)
    repository = TasksRepository(session)
    audit = AuditRepository(session)
    try:
        result = await repository.complete_task(normalized_task_id)
        if result.task is None:
            await session.rollback()
            raise _safe_exception(
                status.HTTP_404_NOT_FOUND,
                "task_not_found",
                "Task was not found.",
            )
        if result.transitioned:
            await audit.record_event(
                event_type=AUDIT_TASK_COMPLETED,
                reason="committed",
                account_id=auth_session.record.account_id,
                provider_identity_id=auth_session.record.provider_identity_id,
                task_id=result.task.id,
            )
        await session.commit()
    except SQLAlchemyError as exc:
        await session.rollback()
        raise _safe_exception(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "store_unavailable",
            "The task list is temporarily unavailable.",
        ) from exc
    return _task_response(result.task)


async def _read_create_title(request: Request) -> str:
    if request.headers.get("content-type", "").split(";")[0] != (
        "application/json"
    ):
        raise _safe_exception(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "invalid_task_payload",
            "Task title is required.",
        )
    try:
        payload = await request.json()
    except json.JSONDecodeError as exc:
        raise _safe_exception(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "invalid_task_payload",
            "Task title is required.",
        ) from exc
    if not isinstance(payload, dict):
        raise _safe_exception(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "invalid_task_payload",
            "Task title is required.",
        )
    if set(payload.keys()) != {"title"}:
        raise _safe_exception(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "invalid_task_payload",
            "Task title is required.",
        )
    title = payload["title"]
    if not isinstance(title, str):
        raise _safe_exception(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "invalid_task_payload",
            "Task title is required.",
        )
    normalized_title = title.strip()
    if not normalized_title:
        raise _safe_exception(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "invalid_task_payload",
            "Task title is required.",
        )
    return normalized_title


async def _ensure_empty_body(request: Request) -> None:
    body = await request.body()
    if body:
        raise _safe_exception(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "invalid_completion_payload",
            "Completion request body is not allowed.",
        )


def _parse_uuid_path(task_id: str) -> str:
    try:
        return str(UUID(task_id))
    except ValueError as exc:
        raise _safe_exception(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "invalid_task_id",
            "Task identifier is invalid.",
        ) from exc


def _task_response(task: TaskRecord) -> TaskResponse:
    return TaskResponse(id=task.id, title=task.title, status=task.status)


def _safe_exception(
    status_code: int,
    code: str,
    message: str,
) -> HTTPException:
    return HTTPException(
        status_code=status_code,
        detail={"code": code, "message": message},
        headers={"Cache-Control": "no-store"},
    )
