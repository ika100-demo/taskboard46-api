---
spec_id: 001-create-and-list-in-memory-tasks
shape: service-python
spec_hash: 8673221ae9d6
summary: In-memory tasks with POST /tasks (validated title, optional due date) and GET /tasks
tasks:
  - id: t1
    title: Add task models and in-memory TaskStore
    files: [src/taskboard46_api/tasks/__init__.py, src/taskboard46_api/tasks/models.py, src/taskboard46_api/tasks/store.py, tests/test_task_models.py, tests/test_task_store.py]
    covers: [AC-001.1, AC-001.2, AC-001.3, AC-001.5, AC-001.6, AC-001.7]
    parallel_safe: true
    depends_on: []
    done: true
  - id: t2
    title: Expose POST /tasks and GET /tasks
    files: [src/taskboard46_api/tasks/router.py, src/taskboard46_api/main.py]
    covers: [AC-001.1, AC-001.2, AC-001.3, AC-001.4, AC-001.5, AC-001.6, AC-001.7]
    parallel_safe: true
    depends_on: [t1]
    done: true
---

# Plan — 001 Create and list in-memory tasks

See [design.md](design.md) for the contract and signatures.

## t1 — Add task models and in-memory TaskStore

**Files:** src/taskboard46_api/tasks/__init__.py, src/taskboard46_api/tasks/models.py, src/taskboard46_api/tasks/store.py, tests/test_task_models.py, tests/test_task_store.py
**Covers:** AC-001.1, AC-001.2, AC-001.3, AC-001.5, AC-001.6, AC-001.7
**Goal:** the validated request model, the response model and a thread-safe, insertion-ordered in-memory store, with unit tests, so the router in t2 only wires them together.

**Implementation notes:**
- `tasks/__init__.py`: package docstring only (no re-exports, so it does not import `router.py` from t2).
- `TaskCreate`: `title` as `Annotated[StrictStr, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]`; `due_date: date | None = None` with a `field_validator("due_date", mode="before")` that accepts `None`, else requires a `str` matching `^\d{4}-\d{2}-\d{2}$` and returns `date.fromisoformat(value)`, raising `ValueError` otherwise (so `"2027-02-30"`, `"31.01.2027"`, `"tomorrow"`, numbers all fail with `loc` ending in `due_date`).
- Unknown fields are ignored (default `extra="ignore"`).
- `Task(id: str, title: str, due_date: date | None)`; serialises `due_date` as `"YYYY-MM-DD"` or `null`.
- `TaskStore`: `add(title, due_date) -> Task` assigns `str(uuid.uuid4())` and appends under a `threading.Lock`; `list() -> list[Task]` returns a copy in insertion order.
- `get_task_store() -> TaskStore` returns one module-level instance.
- Unit tests: trimming, 200 vs 201 characters, whitespace-only, non-string title, each invalid due date example, `null`/absent due date, unique ids, insertion order, `list()` returns a copy.

**Done when:** `tests/test_task_models.py` and `tests/test_task_store.py` pass and `devbox run quality` is green.

## t2 — Expose POST /tasks and GET /tasks

**Files:** src/taskboard46_api/tasks/router.py, src/taskboard46_api/main.py
**Covers:** AC-001.1, AC-001.2, AC-001.3, AC-001.4, AC-001.5, AC-001.6, AC-001.7
**Goal:** the HTTP contract from design.md, mounted on the existing app.

**Implementation notes:**
- `router = APIRouter(tags=["tasks"])`.
- `POST /tasks`: sync handler, body `TaskCreate`, `store: TaskStore = Depends(get_task_store)`, `status_code=201`, `response_model=Task`; returns `store.add(body.title, body.due_date)`.
- `GET /tasks`: sync handler, `response_model=list[Task]`, returns `store.list()`.
- Keep FastAPI's native 422 handler; add no custom exception handler.
- `main.py`: `from .tasks.router import router as tasks_router`; `app.include_router(tasks_router)` after the middleware setup. Leave `/health`, `/ready`, `/ping`, `/metrics` unchanged.
- Log one structured event per created task (`task_created`, `task_id`), never the title.

**Done when:** the acceptance tests for AC-001.1 to AC-001.7 pass (using the `get_task_store` override from design.md for isolation) and `devbox run ci` is green.
