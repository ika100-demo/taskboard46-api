"""Acceptance tests for spec 001: create and list in-memory tasks."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from taskboard46_api.main import app


@pytest.fixture()
def tasks_client() -> Iterator[TestClient]:
    """A client whose app uses an isolated, empty task store."""
    from taskboard46_api.tasks.store import TaskStore, get_task_store

    store = TaskStore()
    app.dependency_overrides[get_task_store] = lambda: store
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()


def _locs(response) -> list[list]:
    return [e["loc"] for e in response.json()["detail"]]


def test_ac_001_1_create_returns_task(tasks_client: TestClient) -> None:  # AC-001.1
    r = tasks_client.post("/tasks", json={"title": "Buy milk", "due_date": "2027-01-31"})
    assert r.status_code == 201
    body = r.json()
    assert isinstance(body["id"], str) and body["id"]
    assert body["title"] == "Buy milk"
    assert body["due_date"] == "2027-01-31"


def test_ac_001_1_ids_are_unique(tasks_client: TestClient) -> None:  # AC-001.1
    ids = {tasks_client.post("/tasks", json={"title": f"t{i}"}).json()["id"] for i in range(5)}
    assert len(ids) == 5


def test_ac_001_2_missing_due_date_is_null(tasks_client: TestClient) -> None:  # AC-001.2
    r = tasks_client.post("/tasks", json={"title": "Buy milk"})
    assert r.status_code == 201
    assert r.json()["due_date"] is None


def test_ac_001_2_null_due_date_is_null(tasks_client: TestClient) -> None:  # AC-001.2
    r = tasks_client.post("/tasks", json={"title": "Buy milk", "due_date": None})
    assert r.status_code == 201
    assert r.json()["due_date"] is None


def test_ac_001_3_list_returns_created_oldest_first(tasks_client: TestClient) -> None:  # AC-001.3
    created = [
        tasks_client.post("/tasks", json={"title": "first", "due_date": "2027-01-31"}).json(),
        tasks_client.post("/tasks", json={"title": "second"}).json(),
        tasks_client.post("/tasks", json={"title": "third", "due_date": "2026-05-01"}).json(),
    ]
    r = tasks_client.get("/tasks")
    assert r.status_code == 200
    assert r.json() == created
    assert [t["title"] for t in r.json()] == ["first", "second", "third"]


def test_ac_001_4_empty_list(tasks_client: TestClient) -> None:  # AC-001.4
    r = tasks_client.get("/tasks")
    assert r.status_code == 200
    assert r.json() == []


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"title": None},
        {"title": 123},
        {"title": ["a"]},
        {"title": ""},
        {"title": "   "},
        {"title": "x" * 201},
        {"title": " " + "x" * 201 + " "},
    ],
)
def test_ac_001_5_invalid_title_rejected(tasks_client: TestClient, body: dict) -> None:  # AC-001.5
    r = tasks_client.post("/tasks", json=body)
    assert r.status_code == 422
    assert ["body", "title"] in _locs(r)
    assert tasks_client.get("/tasks").json() == []


def test_ac_001_5_title_of_200_chars_accepted(tasks_client: TestClient) -> None:  # AC-001.5
    r = tasks_client.post("/tasks", json={"title": "x" * 200})
    assert r.status_code == 201


@pytest.mark.parametrize(
    "due", ["31.01.2027", "2027-02-30", "tomorrow", "", "2027-13-01", 20270131, "2027-1-5"]
)
def test_ac_001_6_invalid_due_date_rejected(
    tasks_client: TestClient, due: object
) -> None:  # AC-001.6
    r = tasks_client.post("/tasks", json={"title": "Buy milk", "due_date": due})
    assert r.status_code == 422
    assert ["body", "due_date"] in _locs(r)
    assert tasks_client.get("/tasks").json() == []


def test_ac_001_7_title_is_trimmed(tasks_client: TestClient) -> None:  # AC-001.7
    r = tasks_client.post("/tasks", json={"title": "  Buy milk  "})
    assert r.status_code == 201
    assert r.json()["title"] == "Buy milk"
    assert tasks_client.get("/tasks").json()[0]["title"] == "Buy milk"
