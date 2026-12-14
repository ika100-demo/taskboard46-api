"""Smoke tests for spec 001 (AC-001.1 to AC-001.3): base URL only, own data only."""

from __future__ import annotations

import json
import urllib.request
import uuid

import pytest


def _post(base: str, payload: dict) -> tuple[int, dict]:
    req = urllib.request.Request(
        base + "/tasks",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=10) as response:
        return response.status, json.load(response)


def _list(base: str) -> list[dict]:
    with urllib.request.urlopen(base + "/tasks", timeout=10) as response:
        assert response.status == 200
        return json.load(response)


@pytest.mark.smoke
@pytest.mark.writes
def test_smoke_create_task_with_due_date(smoke_base_url: str) -> None:  # AC-001.1
    title = f"smoke-{uuid.uuid4()}"
    status, body = _post(smoke_base_url, {"title": title, "due_date": "2027-01-31"})
    assert status == 201
    assert isinstance(body["id"], str)
    assert body["title"] == title
    assert body["due_date"] == "2027-01-31"


@pytest.mark.smoke
@pytest.mark.writes
def test_smoke_create_task_without_due_date(smoke_base_url: str) -> None:  # AC-001.2
    status, body = _post(smoke_base_url, {"title": f"smoke-{uuid.uuid4()}"})
    assert status == 201
    assert body["due_date"] is None


@pytest.mark.smoke
@pytest.mark.writes
def test_smoke_list_contains_created_in_order(smoke_base_url: str) -> None:  # AC-001.3
    created = [
        _post(smoke_base_url, {"title": f"smoke-{uuid.uuid4()}", "due_date": "2027-01-31"})[1],
        _post(smoke_base_url, {"title": f"smoke-{uuid.uuid4()}"})[1],
    ]
    listed = _list(smoke_base_url)
    mine = [t for t in listed if t["id"] in {c["id"] for c in created}]
    assert mine == created


@pytest.mark.smoke
def test_smoke_list_tasks_is_an_array(smoke_base_url: str) -> None:  # AC-001.3
    assert isinstance(_list(smoke_base_url), list)
