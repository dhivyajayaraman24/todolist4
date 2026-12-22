"""Task persistence operations for the shared to-do list."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

OPEN_STATUS = "open"
COMPLETED_STATUS = "completed"


@dataclass(frozen=True)
class TaskRecord:
    """A persisted task row."""

    id: str
    title: str
    status: str
    created_at: Any
    completed_at: Any | None


@dataclass(frozen=True)
class CompletionResult:
    """Result of a conditional completion attempt."""

    task: TaskRecord | None
    transitioned: bool


class TasksRepository:
    """Persist and query tasks using an existing transaction/session."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create_task(self, title: str) -> TaskRecord:
        """Create a task in open status and return the stored row."""
        normalized_title = title.strip()
        if not normalized_title:
            raise ValueError("Task title is required.")
        task_id = str(uuid4())
        await self.session.execute(
            text(
                """
                INSERT INTO task (id, title, status)
                VALUES (:id, :title, :status)
                """
            ),
            {
                "id": task_id,
                "title": normalized_title,
                "status": OPEN_STATUS,
            },
        )
        task = await self.get_task(task_id)
        if task is None:
            raise RuntimeError("Created task could not be loaded.")
        return task

    async def list_tasks(self) -> list[TaskRecord]:
        """List tasks with open items before completed items."""
        result = await self.session.execute(
            text(
                """
                SELECT id, title, status, created_at, completed_at
                FROM task
                ORDER BY
                    CASE status
                        WHEN 'open' THEN 0
                        ELSE 1
                    END,
                    id
                """
            )
        )
        return [_task_from_mapping(row) for row in result.mappings().all()]

    async def get_task(self, task_id: str) -> TaskRecord | None:
        """Load a task by stable identifier."""
        result = await self.session.execute(
            text(
                """
                SELECT id, title, status, created_at, completed_at
                FROM task
                WHERE id = :id
                """
            ),
            {"id": task_id},
        )
        row = result.mappings().one_or_none()
        if row is None:
            return None
        return _task_from_mapping(row)

    async def complete_task(self, task_id: str) -> CompletionResult:
        """Mark an open task completed once and return the stored row."""
        completed_at = datetime.now(UTC)
        result = await self.session.execute(
            text(
                """
                UPDATE task
                SET status = :completed_status,
                    completed_at = :completed_at
                WHERE id = :id
                    AND status = :open_status
                """
            ),
            {
                "id": task_id,
                "completed_at": completed_at,
                "completed_status": COMPLETED_STATUS,
                "open_status": OPEN_STATUS,
            },
        )
        task = await self.get_task(task_id)
        return CompletionResult(
            task=task,
            transitioned=result.rowcount == 1,
        )

    async def seed_starter_task(
        self,
        *,
        seed_key: str,
        title: str,
        status: str,
    ) -> bool:
        """Create a starter task once using stable seed bookkeeping."""
        normalized_title = title.strip()
        if not normalized_title:
            raise ValueError("Task title is required.")
        if status not in {OPEN_STATUS, COMPLETED_STATUS}:
            raise ValueError("Task status is invalid.")
        result = await self.session.execute(
            text(
                """
                SELECT details
                FROM seed_bookkeeping
                WHERE seed_key = :seed_key
                """
            ),
            {"seed_key": seed_key},
        )
        if result.mappings().one_or_none() is not None:
            return False

        task_id = f"seed-{seed_key}"
        completed_at = (
            datetime.now(UTC) if status == COMPLETED_STATUS else None
        )
        await self.session.execute(
            text(
                """
                INSERT INTO task (id, title, status, completed_at)
                VALUES (:id, :title, :status, :completed_at)
                """
            ),
            {
                "id": task_id,
                "title": normalized_title,
                "status": status,
                "completed_at": completed_at,
            },
        )
        await self.session.execute(
            text(
                """
                INSERT INTO seed_bookkeeping (seed_key, details)
                VALUES (:seed_key, :details)
                """
            ),
            {
                "seed_key": seed_key,
                "details": json.dumps({"taskId": task_id}, sort_keys=True),
            },
        )
        return True


def _task_from_mapping(row: Any) -> TaskRecord:
    """Convert a SQLAlchemy mapping into a task record."""
    return TaskRecord(
        id=row["id"],
        title=row["title"],
        status=row["status"],
        created_at=row["created_at"],
        completed_at=row["completed_at"],
    )
