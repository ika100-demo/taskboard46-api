"""Postgres-backed task store (psycopg 3 with a sync connection pool)."""

from __future__ import annotations

import threading
import uuid
from datetime import date

import psycopg
import structlog
from psycopg_pool import ConnectionPool, PoolTimeout

from .models import Task
from .store import StorageUnavailableError

log = structlog.get_logger(__name__)

_SCHEMA_LOCK_KEY = 4600200
_CREATE_TABLE = """
CREATE TABLE IF NOT EXISTS tasks (
    seq        bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id         uuid NOT NULL UNIQUE,
    title      text NOT NULL CHECK (char_length(title) BETWEEN 1 AND 200),
    due_date   date,
    created_at timestamptz NOT NULL DEFAULT now()
)
"""
_CHECKOUT_TIMEOUT = 2.5
_PING_CHECKOUT_TIMEOUT = 1.0


class PostgresTaskStore:
    """Stores tasks in a Postgres table, oldest first by creation order."""

    def __init__(self, database_url: str) -> None:
        self._pool = ConnectionPool(
            conninfo=database_url,
            min_size=1,
            max_size=5,
            open=False,
            name="tasks",
            kwargs={
                "autocommit": True,
                "connect_timeout": 3,
                "options": "-c statement_timeout=3000",
            },
            check=ConnectionPool.check_connection,
            reconnect_timeout=5,
        )
        self._schema_ready = False
        self._schema_lock = threading.Lock()

    def open(self) -> None:
        self._pool.open(wait=False)
        try:
            self._ensure_schema()
        except StorageUnavailableError:
            log.warning("task_schema_deferred")

    def close(self) -> None:
        self._pool.close()

    def _ensure_schema(self) -> None:
        if self._schema_ready:
            return
        with self._schema_lock:
            if self._schema_ready:
                return
            try:
                with (
                    self._pool.connection(timeout=_CHECKOUT_TIMEOUT) as conn,
                    conn.transaction(),
                ):
                    conn.execute("SELECT pg_advisory_xact_lock(%s)", (_SCHEMA_LOCK_KEY,))
                    conn.execute(_CREATE_TABLE)
            except (psycopg.OperationalError, PoolTimeout) as exc:
                log.warning("task_storage_unavailable", operation="ensure_schema")
                raise StorageUnavailableError from exc
            self._schema_ready = True
            log.info("task_schema_ready")

    def add(self, title: str, due_date: date | None) -> Task:
        self._ensure_schema()
        task_id = uuid.uuid4()
        try:
            with self._pool.connection(timeout=_CHECKOUT_TIMEOUT) as conn:
                conn.execute(
                    "INSERT INTO tasks (id, title, due_date) VALUES (%s, %s, %s)",
                    (task_id, title, due_date),
                )
        except (psycopg.OperationalError, PoolTimeout) as exc:
            log.warning("task_storage_unavailable", operation="add")
            raise StorageUnavailableError from exc
        return Task(id=str(task_id), title=title, due_date=due_date)

    def list(self) -> list[Task]:
        self._ensure_schema()
        try:
            with self._pool.connection(timeout=_CHECKOUT_TIMEOUT) as conn:
                rows = conn.execute("SELECT id, title, due_date FROM tasks ORDER BY seq").fetchall()
        except (psycopg.OperationalError, PoolTimeout) as exc:
            log.warning("task_storage_unavailable", operation="list")
            raise StorageUnavailableError from exc
        return [Task(id=str(row[0]), title=row[1], due_date=row[2]) for row in rows]

    def ping(self) -> bool:
        try:
            self._ensure_schema()
            with (
                self._pool.connection(timeout=_PING_CHECKOUT_TIMEOUT) as conn,
                conn.transaction(),
            ):
                conn.execute("SET LOCAL statement_timeout = 1000")
                conn.execute("SELECT 1")
        except (StorageUnavailableError, psycopg.Error, PoolTimeout):
            return False
        return True
