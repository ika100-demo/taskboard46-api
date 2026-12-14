"""Pydantic models for tasks."""

from __future__ import annotations

import re
from datetime import date
from typing import Annotated, Any

from pydantic import BaseModel, StrictStr, StringConstraints, field_validator

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class TaskCreate(BaseModel):
    """Request body for creating a task; unknown fields are ignored."""

    title: Annotated[
        StrictStr,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=200),
    ]
    due_date: date | None = None

    @field_validator("due_date", mode="before")
    @classmethod
    def _parse_due_date(cls, value: Any) -> date | None:
        if value is None:
            return None
        if not isinstance(value, str) or not _DATE_RE.match(value):
            raise ValueError("due_date must be a date in YYYY-MM-DD format")
        return date.fromisoformat(value)


class Task(BaseModel):
    """A stored task."""

    id: str
    title: str
    due_date: date | None
