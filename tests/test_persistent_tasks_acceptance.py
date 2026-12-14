"""Acceptance tests for spec 002: persistent tasks in Postgres.

Run against a real Postgres: TEST_DATABASE_URL when set, else a testcontainers Postgres.
Imports of the new code happen inside fixtures and tests, so collection works before it exists.
"""

from __future__ import annotations

import importlib.util
import os
import time
from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager
from pathlib import Path

import psycopg
import pytest
from fastapi.testclient import TestClient

STORAGE_DOWN = {"detail": "Task storage is unavailable. Please try again later."}


@pytest.fixture(scope="session")
def postgres_url() -> Iterator[str]:
    url = os.environ.get("TEST_DATABASE_URL")
    if url:
        yield url
        return
    from testcontainers.postgres import PostgresContainer

    with PostgresContainer("postgres:16-alpine", driver=None) as container:
        yield container.get_connection_url()


@pytest.fixture()
def db_url(postgres_url: str) -> str:
    """The database URL with no tasks table (AC-002.1's precondition)."""
    with psycopg.connect(postgres_url, autocommit=True) as conn:
        conn.execute("DROP TABLE IF EXISTS tasks")
    return postgres_url


@pytest.fixture()
def start_service(monkeypatch: pytest.MonkeyPatch) -> Iterator[Callable[[str], TestClient]]:
    """Start a service instance (lifespan included) on a database URL; stops all on teardown."""
    stack = ExitStack()

    def start(url: str) -> TestClient:
        from taskboard46_api.main import create_app

        monkeypatch.setenv("DATABASE_URL", url)
        return stack.enter_context(TestClient(create_app()))

    try:
        yield start
    finally:
        stack.close()


@contextmanager
def _service(url: str, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    from taskboard46_api.main import create_app

    monkeypatch.setenv("DATABASE_URL", url)
    with TestClient(create_app()) as client:
        yield client


@pytest.fixture()
def db_proxy(db_url: str) -> Iterator[object]:
    path = Path(__file__).resolve().parent.parent / "scripts" / "outage_proxy.py"
    spec = importlib.util.spec_from_file_location("outage_proxy", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    with module.OutageProxy.for_url(db_url) as proxy:
        yield proxy


def _wait_ready(client: TestClient, seconds: float = 15.0) -> bool:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if client.get("/ready").status_code == 200:
            return True
        time.sleep(0.5)
    return False


def _count_rows(url: str) -> int:
    with psycopg.connect(url, autocommit=True) as conn:
        row = conn.execute("SELECT count(*) FROM tasks").fetchone()
    assert row is not None
    return int(row[0])


def test_ac_002_1_empty_database_gets_schema_and_serves(
    db_url: str, start_service: Callable[[str], TestClient]
) -> None:  # AC-002.1
    client = start_service(db_url)
    ready = client.get("/ready")
    assert ready.status_code == 200
    assert ready.json() == {"status": "ready"}
    listed = client.get("/tasks")
    assert listed.status_code == 200
    assert listed.json() == []


def test_ac_002_1_service_created_the_tasks_table(
    db_url: str, start_service: Callable[[str], TestClient]
) -> None:  # AC-002.1
    start_service(db_url)
    assert _count_rows(db_url) == 0


def test_ac_002_2_tasks_survive_a_restart_oldest_first(
    db_url: str, monkeypatch: pytest.MonkeyPatch
) -> None:  # AC-002.2
    with _service(db_url, monkeypatch) as first:
        created = [
            first.post("/tasks", json={"title": "first", "due_date": "2027-01-31"}).json(),
            first.post("/tasks", json={"title": "second"}).json(),
            first.post("/tasks", json={"title": "third", "due_date": "2026-05-01"}).json(),
        ]
    with _service(db_url, monkeypatch) as second:
        r = second.get("/tasks")
        assert r.status_code == 200
        assert r.json() == created
        assert [t["title"] for t in r.json()] == ["first", "second", "third"]


def test_ac_002_3_two_instances_share_tasks_in_the_same_order(
    db_url: str, monkeypatch: pytest.MonkeyPatch
) -> None:  # AC-002.3
    with _service(db_url, monkeypatch) as a, _service(db_url, monkeypatch) as b:
        t1 = a.post("/tasks", json={"title": "from a"}).json()
        t2 = b.post("/tasks", json={"title": "from b"}).json()
        t3 = a.post("/tasks", json={"title": "again a", "due_date": "2027-02-01"}).json()
        list_a = a.get("/tasks")
        list_b = b.get("/tasks")
        assert list_a.status_code == list_b.status_code == 200
        assert list_a.json() == list_b.json() == [t1, t2, t3]


def test_ac_002_4_created_task_is_listed_with_same_fields(
    db_url: str, start_service: Callable[[str], TestClient]
) -> None:  # AC-002.4
    client = start_service(db_url)
    r = client.post("/tasks", json={"title": "Buy milk", "due_date": "2027-01-31"})
    assert r.status_code == 201
    created = r.json()
    assert created["title"] == "Buy milk"
    assert created["due_date"] == "2027-01-31"
    listed = client.get("/tasks").json()
    match = [t for t in listed if t["id"] == created["id"]]
    assert len(match) == 1
    assert match[0]["title"] == "Buy milk"
    assert match[0]["due_date"] == "2027-01-31"


def test_ac_002_4_listed_on_another_instance(
    db_url: str, monkeypatch: pytest.MonkeyPatch
) -> None:  # AC-002.4
    with _service(db_url, monkeypatch) as a, _service(db_url, monkeypatch) as b:
        created = a.post("/tasks", json={"title": "Buy milk", "due_date": "2027-01-31"}).json()
        listed = b.get("/tasks").json()
        assert {"id": created["id"], "title": "Buy milk", "due_date": "2027-01-31"} in listed


def test_ac_002_5_post_and_get_answer_503_when_database_is_down(
    db_url: str, db_proxy: object, start_service: Callable[[str], TestClient]
) -> None:  # AC-002.5
    client = start_service(db_proxy.url)  # type: ignore[attr-defined]
    assert client.get("/ready").status_code == 200
    db_proxy.cut()  # type: ignore[attr-defined]

    started = time.monotonic()
    posted = client.post("/tasks", json={"title": "lost"})
    assert posted.status_code == 503
    assert posted.json() == STORAGE_DOWN
    assert time.monotonic() - started < 6

    started = time.monotonic()
    listed = client.get("/tasks")
    assert listed.status_code == 503
    assert listed.json() == STORAGE_DOWN
    assert time.monotonic() - started < 6


def test_ac_002_5_nothing_is_stored_during_the_outage(
    db_url: str, db_proxy: object, start_service: Callable[[str], TestClient]
) -> None:  # AC-002.5
    client = start_service(db_proxy.url)  # type: ignore[attr-defined]
    assert client.get("/ready").status_code == 200
    db_proxy.cut()  # type: ignore[attr-defined]
    assert client.post("/tasks", json={"title": "lost"}).status_code == 503
    db_proxy.restore()  # type: ignore[attr-defined]
    assert _count_rows(db_url) == 0


def test_ac_002_6_ready_503_and_health_200_when_database_is_down(
    db_url: str, db_proxy: object, start_service: Callable[[str], TestClient]
) -> None:  # AC-002.6
    client = start_service(db_proxy.url)  # type: ignore[attr-defined]
    assert client.get("/ready").status_code == 200
    db_proxy.cut()  # type: ignore[attr-defined]
    assert client.get("/ready").status_code == 503
    health = client.get("/health")
    assert health.status_code == 200
    assert health.json() == {"status": "ok"}


def test_ac_002_7_service_recovers_without_restart(
    db_url: str, db_proxy: object, start_service: Callable[[str], TestClient]
) -> None:  # AC-002.7
    client = start_service(db_proxy.url)  # type: ignore[attr-defined]
    assert client.get("/ready").status_code == 200
    db_proxy.cut()  # type: ignore[attr-defined]
    assert client.get("/tasks").status_code == 503
    db_proxy.restore()  # type: ignore[attr-defined]

    assert _wait_ready(client), "GET /ready did not answer 200 within 15 s after restore"
    posted = client.post("/tasks", json={"title": "back again"})
    assert posted.status_code == 201
    listed = client.get("/tasks")
    assert listed.status_code == 200
    assert [t["id"] for t in listed.json()] == [posted.json()["id"]]
