"""Thread-safe in-memory task store."""

from __future__ import annotations

import threading
import uuid
from datetime import date
from typing import Protocol

from fastapi import Request

from .models import Task

STORAGE_UNAVAILABLE_DETAIL = "Task storage is unavailable. Please try again later."


class StorageUnavailableError(Exception):
    """The task storage cannot be reached or a call timed out."""


class TaskRepository(Protocol):
    """What the routes need from a task store."""

    def add(self, title: str, due_date: date | None) -> Task:
        """Store a task; raises StorageUnavailableError."""
        ...

    def list(self) -> list[Task]:
        """Tasks oldest first; raises StorageUnavailableError."""
        ...

    def ping(self) -> bool:
        """True when the store is usable; never raises."""
        ...


class TaskStore:
    """Keeps tasks in insertion order."""

    def __init__(self) -> None:
        self._tasks: list[Task] = []
        self._lock = threading.Lock()

    def add(self, title: str, due_date: date | None) -> Task:
        task = Task(id=str(uuid.uuid4()), title=title, due_date=due_date)
        with self._lock:
            self._tasks.append(task)
        return task

    def list(self) -> list[Task]:
        with self._lock:
            return self._tasks.copy()

    def ping(self) -> bool:
        return True


def get_task_store(request: Request) -> TaskRepository:
    """The store the app lifespan put on the app state."""
    store: TaskRepository = request.app.state.task_store
    return store
