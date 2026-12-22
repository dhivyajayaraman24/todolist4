"""FastAPI entrypoint for the BuildIQ preview backend."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from api.auth import router as auth_router
from api.db import get_session, initialize_database
from api.membership import (
    AuthorizedSession,
    require_authorized_session,
    require_csrf_token,
)
from api.preview_auth import router as preview_router
from api.settings import get_settings
from api.tasks_repository import TaskRecord, TasksRepository

SessionDependency = Annotated[AsyncSession, Depends(get_session)]
AuthorizedSessionDependency = Annotated[
    AuthorizedSession,
    Depends(require_authorized_session),
]
CsrfDependency = Annotated[None, Depends(require_csrf_token)]


class HealthResponse(BaseModel):
    """Health check response body."""

    status: str


class TaskResponse(BaseModel):
    """Task response returned to the React app."""

    id: str
    title: str
    status: str
    created_at: str
    completed_at: str | None


class CreateTaskRequest(BaseModel):
    """Request body for creating a task."""

    title: str = Field(min_length=1)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Initialize shared backend resources during application startup."""
    await initialize_database()
    yield


app = FastAPI(title="Shared To-Do List API", lifespan=lifespan)

app.include_router(auth_router)
if get_settings().preview_mode:
    app.include_router(preview_router)


@app.get(
    "/api/health",
    response_model=HealthResponse,
    summary="Health check",
)
async def health_check() -> HealthResponse:
    """Return service health for preview smoke checks."""
    return HealthResponse(status="ok")


@app.get(
    "/api/tasks",
    response_model=list[TaskResponse],
    summary="List tasks",
)
async def list_tasks(
    _: AuthorizedSessionDependency,
    session: SessionDependency,
) -> list[TaskResponse]:
    """List tasks for an authorized session."""
    repository = TasksRepository(session)
    tasks = await repository.list_tasks()
    return [_task_response(task) for task in tasks]


@app.post(
    "/api/tasks",
    response_model=TaskResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create task",
)
async def create_task(
    payload: CreateTaskRequest,
    _: AuthorizedSessionDependency,
    __: CsrfDependency,
    session: SessionDependency,
) -> TaskResponse:
    """Create a task for an authorized session."""
    repository = TasksRepository(session)
    task = await repository.create_task(payload.title)
    await session.commit()
    return _task_response(task)


@app.put(
    "/api/tasks/{task_id}/completion",
    response_model=TaskResponse,
    summary="Complete task",
)
async def complete_task(
    task_id: str,
    _: AuthorizedSessionDependency,
    __: CsrfDependency,
    session: SessionDependency,
) -> TaskResponse:
    """Mark a task complete for an authorized session."""
    repository = TasksRepository(session)
    result = await repository.complete_task(task_id)
    await session.commit()
    if result.task is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND)
    return _task_response(result.task)


def _task_response(task: TaskRecord) -> TaskResponse:
    return TaskResponse(
        id=task.id,
        title=task.title,
        status=task.status,
        created_at=str(task.created_at),
        completed_at=(
            None if task.completed_at is None else str(task.completed_at)
        ),
    )
