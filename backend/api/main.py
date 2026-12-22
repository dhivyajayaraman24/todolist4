"""FastAPI entrypoint for the BuildIQ preview backend."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from pydantic import BaseModel

from api.db import initialize_database


class HealthResponse(BaseModel):
    """Health check response body."""

    status: str


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Initialize shared backend resources during application startup."""
    await initialize_database()
    yield


app = FastAPI(title="Shared To-Do List API", lifespan=lifespan)


@app.get(
    "/api/health",
    response_model=HealthResponse,
    summary="Health check",
)
async def health_check() -> HealthResponse:
    """Return service health for preview smoke checks."""
    return HealthResponse(status="ok")
