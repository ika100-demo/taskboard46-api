"""Unit tests for task models."""

from __future__ import annotations

from datetime import date
from typing import Any

import pytest
from pydantic import ValidationError

from taskboard46_api.tasks.models import Task, TaskCreate


def test_title_is_trimmed() -> None:
    assert TaskCreate(title="  Buy milk  ").title == "Buy milk"  # type: ignore[call-arg]


def test_title_length_limits() -> None:
    assert len(TaskCreate(title="a" * 200).title) == 200  # type: ignore[call-arg]
    with pytest.raises(ValidationError):
        TaskCreate(title="a" * 201)  # type: ignore[call-arg]


@pytest.mark.parametrize("title", ["", "   ", 5, None, ["x"]])
def test_invalid_title(title: Any) -> None:
    with pytest.raises(ValidationError) as exc:
        TaskCreate(title=title)
    assert exc.value.errors()[0]["loc"] == ("title",)


def test_missing_title() -> None:
    with pytest.raises(ValidationError) as exc:
        TaskCreate.model_validate({})
    assert exc.value.errors()[0]["loc"] == ("title",)


def test_valid_due_date() -> None:
    task = TaskCreate(title="x", due_date="2027-01-31")  # type: ignore[arg-type,call-arg]
    assert task.due_date == date(2027, 1, 31)


def test_null_and_absent_due_date() -> None:
    assert TaskCreate.model_validate({"title": "x"}).due_date is None
    assert TaskCreate.model_validate({"title": "x", "due_date": None}).due_date is None


@pytest.mark.parametrize("value", ["31.01.2027", "2027-02-30", "tomorrow", 20270131, ""])
def test_invalid_due_date(value: Any) -> None:
    with pytest.raises(ValidationError) as exc:
        TaskCreate.model_validate({"title": "x", "due_date": value})
    assert exc.value.errors()[0]["loc"] == ("due_date",)


def test_unknown_fields_ignored() -> None:
    assert TaskCreate.model_validate({"title": "x", "foo": 1}).title == "x"


def test_task_serialises_due_date() -> None:
    assert Task(id="1", title="x", due_date=date(2027, 1, 31)).model_dump(mode="json") == {
        "id": "1",
        "title": "x",
        "due_date": "2027-01-31",
    }
    assert Task(id="1", title="x", due_date=None).model_dump(mode="json")["due_date"] is None
