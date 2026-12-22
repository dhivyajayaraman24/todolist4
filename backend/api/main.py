"""FastAPI entrypoint for the BuildIQ preview backend."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Cookie, Depends, FastAPI, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from api.db import get_session, initialize_database
from api.preview_auth import SESSION_COOKIE_NAME
from api.preview_auth import router as preview_router
from api.session_store import SessionRecord, SessionStore
from api.settings import get_settings
from api.tasks_repository import TaskRecord, TasksRepository

SessionDependency = Annotated[AsyncSession, Depends(get_session)]
SessionCookie = Annotated[
    str | None,
    Cookie(alias=SESSION_COOKIE_NAME),
]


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

if get_settings().preview_mode:
    app.include_router(preview_router)


async def _require_preview_session(
    session: SessionDependency,
    identifier: SessionCookie = None,
) -> SessionRecord:
    if identifier is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED)
    record = await SessionStore(session).get_session(identifier)
    if record is None or record.identity_provenance != "preview":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED)
    return record


PreviewSessionDependency = Annotated[
    SessionRecord,
    Depends(_require_preview_session),
]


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
    _: PreviewSessionDependency,
    session: SessionDependency,
) -> list[TaskResponse]:
    """List tasks for a signed-in preview session."""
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
    _: PreviewSessionDependency,
    session: SessionDependency,
) -> TaskResponse:
    """Create a task for a signed-in preview session."""
    repository = TasksRepository(session)
    task = await repository.create_task(payload.title)
    await session.commit()
    return _task_response(task)


@app.post(
    "/api/tasks/{task_id}/complete",
    response_model=TaskResponse,
    summary="Complete task",
)
async def complete_task(
    task_id: str,
    _: PreviewSessionDependency,
    session: SessionDependency,
) -> TaskResponse:
    """Mark a task complete for a signed-in preview session."""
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
