"""Unit tests of PostgresTaskStore's error handling (SQL paths: acceptance tests)."""

from __future__ import annotations

import psycopg
import pytest
from psycopg_pool import PoolTimeout

from taskboard46_api.tasks.postgres import PostgresTaskStore
from taskboard46_api.tasks.store import StorageUnavailableError, TaskStore

URL = "postgresql://user:secret@127.0.0.1:1/db"


@pytest.fixture
def store() -> PostgresTaskStore:
    return PostgresTaskStore(URL)


@pytest.mark.parametrize("error", [PoolTimeout("t"), psycopg.OperationalError("down")])
def test_add_maps_storage_errors(store, mocker, error) -> None:
    mocker.patch.object(store._pool, "connection", side_effect=error)
    store._schema_ready = True
    with pytest.raises(StorageUnavailableError):
        store.add("x", None)


@pytest.mark.parametrize("error", [PoolTimeout("t"), psycopg.OperationalError("down")])
def test_list_maps_storage_errors(store, mocker, error) -> None:
    mocker.patch.object(store._pool, "connection", side_effect=error)
    store._schema_ready = True
    with pytest.raises(StorageUnavailableError):
        store.list()


@pytest.mark.parametrize("error", [PoolTimeout("t"), psycopg.OperationalError("down")])
def test_ensure_schema_maps_storage_errors(store, mocker, error) -> None:
    mocker.patch.object(store._pool, "connection", side_effect=error)
    with pytest.raises(StorageUnavailableError):
        store._ensure_schema()
    assert store._schema_ready is False


@pytest.mark.parametrize("error", [PoolTimeout("t"), psycopg.OperationalError("down")])
def test_ping_returns_false_and_never_raises(store, mocker, error) -> None:
    mocker.patch.object(store._pool, "connection", side_effect=error)
    assert store.ping() is False


def test_open_defers_schema_when_database_is_down(store, mocker) -> None:
    opened = mocker.patch.object(store._pool, "open")
    mocker.patch.object(store._pool, "connection", side_effect=PoolTimeout("t"))
    store.open()
    opened.assert_called_once_with(wait=False)
    assert store._schema_ready is False


def test_close_closes_the_pool(store, mocker) -> None:
    closed = mocker.patch.object(store._pool, "close")
    store.close()
    closed.assert_called_once_with()


def test_in_memory_store_ping_is_true() -> None:
    assert TaskStore().ping() is True
