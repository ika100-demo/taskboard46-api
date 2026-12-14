"""Shared pytest fixtures."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from taskboard46_api.main import app
from taskboard46_api.tasks.store import TaskStore, get_task_store


@pytest.fixture()
def client() -> Iterator[TestClient]:
    """A TestClient for the application with an in-memory store (no database)."""
    app.dependency_overrides[get_task_store] = TaskStore
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.pop(get_task_store, None)


@pytest.fixture()
def contract_send() -> Iterator[Any]:
    """Contract check sender: through the app in-process with an in-memory store."""
    store = TaskStore()
    app.dependency_overrides[get_task_store] = lambda: store
    test_client = TestClient(app)

    def send(endpoint: str, body: dict[str, Any]) -> tuple[int, Any]:
        method, path = endpoint.split(" ", 1)
        response = test_client.request(method, path, json=body)
        try:
            return response.status_code, response.json()
        except ValueError:
            return response.status_code, response.text

    try:
        yield send
    finally:
        app.dependency_overrides.pop(get_task_store, None)
