"""Unit tests for the in-memory task store."""

from __future__ import annotations

from datetime import date

from taskboard46_api.tasks.store import TaskStore, get_task_store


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


def test_get_task_store_is_singleton() -> None:
    assert get_task_store() is get_task_store()
