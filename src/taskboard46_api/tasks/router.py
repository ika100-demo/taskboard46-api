"""HTTP routes for tasks."""

from __future__ import annotations

from typing import Annotated

import structlog
from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

from .models import Task, TaskCreate
from .store import STORAGE_UNAVAILABLE_DETAIL, TaskRepository, get_task_store

router = APIRouter(tags=["tasks"])
logger = structlog.get_logger(__name__)

StoreDep = Annotated[TaskRepository, Depends(get_task_store)]


@router.post("/tasks", status_code=201, response_model=Task)
def create_task(body: TaskCreate, store: StoreDep) -> Task:
    """Create a task."""
    task = store.add(body.title, body.due_date)
    logger.info("task_created", task_id=task.id)
    return task


@router.get("/tasks", response_model=list[Task])
def list_tasks(store: StoreDep) -> list[Task]:
    """List all tasks, oldest first."""
    return store.list()


def storage_unavailable_handler(request: Request, exc: Exception) -> JSONResponse:
    """Answer 503 with the contract's body when the task storage fails."""
    return JSONResponse(status_code=503, content={"detail": STORAGE_UNAVAILABLE_DETAIL})
