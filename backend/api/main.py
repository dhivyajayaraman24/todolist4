"""FastAPI entrypoint for the BuildIQ preview backend."""

from fastapi import FastAPI
from pydantic import BaseModel


class HealthResponse(BaseModel):
    """Health check response body."""

    status: str


app = FastAPI(title="Shared To-Do List API")


@app.get(
    "/api/health",
    response_model=HealthResponse,
    summary="Health check",
)
async def health_check() -> HealthResponse:
    """Return service health for preview smoke checks."""
    return HealthResponse(status="ok")
