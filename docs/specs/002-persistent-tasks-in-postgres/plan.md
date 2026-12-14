---
spec_id: 002-persistent-tasks-in-postgres
shape: service-python
spec_hash: c97b7f03739f
summary: Tasks stored in Postgres (DATABASE_URL, self-created schema, pooled with timeouts), 503 on outage, /ready checks the database
tasks:
  - id: t1
    title: Add psycopg, psycopg-pool and testcontainers dependencies
    files: [pyproject.toml, uv.lock]
    covers: []
    parallel_safe: true
    depends_on: []
    done: true
  - id: t2
    title: Add TaskRepository protocol and PostgresTaskStore
    files: [src/taskboard46_api/tasks/store.py, src/taskboard46_api/tasks/postgres.py, tests/test_postgres_store.py]
    covers: [AC-002.1, AC-002.2, AC-002.3, AC-002.4, AC-002.5, AC-002.7]
    parallel_safe: true
    depends_on: [t1]
    done: true
  - id: t3
    title: Wire the Postgres store into the app, 503 handler and database readiness
    files: [src/taskboard46_api/main.py, src/taskboard46_api/tasks/router.py, src/taskboard46_api/tasks/store.py, tests/conftest.py, tests/test_task_store.py, docs/env-vars.md, docs/project-notes.md]
    covers: [AC-002.1, AC-002.2, AC-002.3, AC-002.4, AC-002.5, AC-002.6, AC-002.7]
    parallel_safe: true
    depends_on: [t2]
    done: true
---

# Plan — 002 Persistent tasks in Postgres

See [design.md](design.md) for the contract, the signatures, the table and the test harness.

## t1 — Add psycopg, psycopg-pool and testcontainers dependencies

**Files:** pyproject.toml, uv.lock
**Covers:** none (packages only)
**Goal:** the packages the store and the acceptance tests import, installed before the tests are written.

**Implementation notes:**
- `[project] dependencies`: add `"psycopg[binary,pool]>=3.2"` (brings `psycopg-pool`).
- `[project.optional-dependencies] dev`: add `"testcontainers[postgres]>=4.8"`.
- Refresh `uv.lock` through the devbox environment (its init hook runs `uv sync --all-extras`); never `uv add` or `pip` directly.

**Done when:** `uv.lock` holds the three packages, `devbox run audit` and `devbox run ci` are green.

## t2 — Add TaskRepository protocol and PostgresTaskStore

**Files:** src/taskboard46_api/tasks/store.py, src/taskboard46_api/tasks/postgres.py, tests/test_postgres_store.py
**Covers:** AC-002.1, AC-002.2, AC-002.3, AC-002.4, AC-002.5, AC-002.7
**Goal:** a Postgres-backed store behind the same interface as the in-memory one, not yet wired into the app (the app keeps working unchanged after this task).

**Implementation notes:**
- `store.py`: add `STORAGE_UNAVAILABLE_DETAIL`, `StorageUnavailableError`, the `TaskRepository` Protocol (`add`, `list`, `ping`) and `TaskStore.ping() -> True`. Leave `TaskStore` behaviour and `get_task_store()` as they are in this task (t3 changes the dependency).
- `postgres.py`: `PostgresTaskStore(database_url)` building the `ConnectionPool` exactly as in design.md (`open=False`, `autocommit`, `connect_timeout=3`, `statement_timeout=3000`, `check=ConnectionPool.check_connection`, `reconnect_timeout=5`, `min_size=1`, `max_size=5`).
- `open()`: `pool.open(wait=False)`, then try `_ensure_schema()`; on `StorageUnavailableError` log `task_schema_deferred` and continue. `close()`: `pool.close()`.
- `_ensure_schema()`: no-op once the flag is set; else in one transaction `SELECT pg_advisory_xact_lock(4600200)` + the `CREATE TABLE IF NOT EXISTS tasks` of design.md, then set the flag and log `task_schema_ready`.
- `add()`: `_ensure_schema()`, `uuid4()`, single `INSERT`, connection checkout `timeout=2.5`; returns `Task(id=str(uuid), title, due_date)`.
- `list()`: `_ensure_schema()`, `SELECT id, title, due_date FROM tasks ORDER BY seq`, `id` as `str`.
- `ping()`: checkout `timeout=1.0`, `_ensure_schema()` when needed, then in a transaction `SET LOCAL statement_timeout = 1000` and `SELECT 1`; returns `False` on any `psycopg.Error`/`PoolTimeout`, never raises.
- Map `psycopg.OperationalError` and `psycopg_pool.PoolTimeout` to `StorageUnavailableError` (chained), logging `task_storage_unavailable` with `operation`; never log `DATABASE_URL` or titles.
- `tests/test_postgres_store.py`: unit tests with `pytest-mock` for the error mapping (`PoolTimeout`, `OperationalError` → `StorageUnavailableError`; `ping()` → `False`), the deferred schema on a failing `open()`, and `TaskStore.ping()`. The SQL paths are exercised by the acceptance tests against a real Postgres.

**Done when:** `tests/test_postgres_store.py` and the existing tests pass and `devbox run quality` is green; the AC-002 acceptance tests still fail until t3.

## t3 — Wire the Postgres store into the app, 503 handler and database readiness

**Files:** src/taskboard46_api/main.py, src/taskboard46_api/tasks/router.py, src/taskboard46_api/tasks/store.py, tests/conftest.py, tests/test_task_store.py, docs/env-vars.md, docs/project-notes.md
**Covers:** AC-002.1, AC-002.2, AC-002.3, AC-002.4, AC-002.5, AC-002.6, AC-002.7
**Goal:** the running service stores tasks in Postgres, answers 503 during an outage, and reports readiness from the database, with the in-process tests kept on the in-memory store.

**Implementation notes:**
- `main.py`: `create_app() -> FastAPI` holding today's setup (middleware, optional `FastAPIInstrumentor`, router, `/health`, `/ready`, `/ping`, `/metrics`) plus a lifespan: read `DATABASE_URL` (unset or empty → `RuntimeError("DATABASE_URL is not set")`), `PostgresTaskStore(url).open()`, `app.state.task_store = store`, `yield`, `store.close()`. Keep `configure_logging`/`configure_tracing` at module level and `app = create_app()`.
- `/ready`: takes `store: TaskRepository = Depends(get_task_store)`; `store.ping()` → `200 {"status": "ready"}`, else `503 {"status": "not ready"}`. `/health` stays independent of the store.
- Register `app.add_exception_handler(StorageUnavailableError, storage_unavailable_handler)`.
- `router.py`: `StoreDep = Annotated[TaskRepository, Depends(get_task_store)]`; add `storage_unavailable_handler` returning `JSONResponse(status_code=503, content={"detail": STORAGE_UNAVAILABLE_DETAIL})`. Routes and their 201/200/422 behaviour stay as they are.
- `store.py`: `get_task_store(request: Request) -> TaskRepository` returns `request.app.state.task_store`; remove the module-level `_store` singleton. Keep `TaskStore` (the spec 001 acceptance tests import it and override `get_task_store`).
- `tests/conftest.py`: the `client` fixture overrides `get_task_store` with a fresh `TaskStore()` (clearing the override afterwards), so `test_health.py` keeps passing without a database; add a `contract_send` override that sends through `TestClient(app)` with the same in-memory override (contract cases have no path parameters); `contract_base` keeps the default `{}`.
- `tests/test_task_store.py`: replace `test_get_task_store_is_singleton` with a test that `get_task_store` returns `request.app.state.task_store` (fake request object); add a test that the missing `DATABASE_URL` fails startup and that `storage_unavailable_handler` answers the exact 503 body.
- `docs/env-vars.md`: a `Database` section with `DATABASE_URL` (required, no default, libpq URL such as `postgresql://host:5432/<db>`, injected by the gitops entry via `uses: [postgres]`).
- `docs/project-notes.md` (new): tests need a real Postgres: Docker for testcontainers, or `TEST_DATABASE_URL` on runners without Docker.

**Done when:** the acceptance tests for AC-002.1 to AC-002.7, the spec 001 acceptance tests and the contract check pass, and `devbox run ci` is green.
