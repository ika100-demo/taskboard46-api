"""Unit tests for the in-memory task store."""

from __future__ import annotations

import json
from datetime import date
from types import SimpleNamespace
from typing import Any, cast

import pytest
from fastapi.testclient import TestClient

from taskboard46_api.main import create_app
from taskboard46_api.tasks.router import storage_unavailable_handler
from taskboard46_api.tasks.store import StorageUnavailableError, TaskStore, get_task_store


def test_add_returns_task() -> None:
    task = TaskStore().add("Buy milk", date(2027, 1, 31))
    assert task.title == "Buy milk"
    assert task.due_date == date(2027, 1, 31)
    assert isinstance(task.id, str)


def test_ids_unique() -> None:
    store = TaskStore()
    ids = {store.add("x", None).id for _ in range(50)}
    assert len(ids) == 50


def test_insertion_order() -> None:
    store = TaskStore()
    for title in ["a", "b", "c"]:
        store.add(title, None)
    assert [t.title for t in store.list()] == ["a", "b", "c"]


def test_list_returns_copy() -> None:
    store = TaskStore()
    store.add("a", None)
    store.list().clear()
    assert len(store.list()) == 1


def test_get_task_store_returns_app_state_store() -> None:
    store = TaskStore()
    request: Any = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(task_store=store)))
    assert get_task_store(request) is store


def test_missing_database_url_fails_startup(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with pytest.raises(RuntimeError, match="DATABASE_URL is not set"), TestClient(create_app()):
        pass


def test_storage_unavailable_handler_answers_503() -> None:
    response = storage_unavailable_handler(cast(Any, None), StorageUnavailableError())
    assert response.status_code == 503
    assert json.loads(bytes(response.body)) == {
        "detail": "Task storage is unavailable. Please try again later."
    }
