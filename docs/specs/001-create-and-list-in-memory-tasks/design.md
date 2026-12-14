# Design — 001 Create and list in-memory tasks

## Decisions

- Tasks live in a new package `taskboard46_api.tasks` (models, store, router), mounted into the existing `app` in `main.py` with `app.include_router`; `main.py` stays the composition root. Feature-local, no ADR.
- The store is a process-local `TaskStore` (insertion-ordered list guarded by a `threading.Lock`, because sync FastAPI endpoints run in a thread pool). Handlers receive it through the FastAPI dependency `get_task_store`, which returns one module-level instance. This keeps the service stateless in configuration and lets tests swap in a fresh store with `app.dependency_overrides` (AC-001.4). Durable storage replaces `TaskStore` behind the same dependency in a later spec.
- Validation uses Pydantic v2 on the request model, so invalid input answers FastAPI's native 422 body (A6), and no task is stored because the handler never runs (AC-001.5, AC-001.6).
- `due_date` is checked by a `mode="before"` validator: the value must be a `str` matching `^\d{4}-\d{2}-\d{2}$` and pass `date.fromisoformat`. Plain `datetime.date` in lax mode would also accept Unix timestamps and datetime strings, which AC-001.6 rejects.
- `title` is a strict `str` (no coercion from numbers), stripped, then 1..200 characters (A3, AC-001.5, AC-001.7).
- `id` is `str(uuid.uuid4())` (A4).
- Unknown request fields are ignored (Pydantic default `extra="ignore"`, A7).
- No new dependencies, environment variables or gitops changes.

## Modules

| Module | Responsibility | New / changed |
|---|---|---|
| `src/taskboard46_api/tasks/__init__.py` | package marker (no re-exports) | new |
| `src/taskboard46_api/tasks/models.py` | `TaskCreate` (request, validation), `Task` (response) | new |
| `src/taskboard46_api/tasks/store.py` | `TaskStore` (`add`, `list`), `get_task_store` dependency | new |
| `src/taskboard46_api/tasks/router.py` | `APIRouter` with `POST /tasks`, `GET /tasks` | new |
| `src/taskboard46_api/main.py` | `app.include_router(tasks_router)` from `.tasks.router` | changed |

Signatures:

```python
class TaskCreate(BaseModel):          # extra fields ignored
    title: Annotated[StrictStr, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    due_date: date | None = None      # before-validator: None, or str "YYYY-MM-DD" that is a real date

class Task(BaseModel):
    id: str
    title: str
    due_date: date | None             # serialised as "YYYY-MM-DD" or null

class TaskStore:
    def add(self, title: str, due_date: date | None) -> Task: ...   # assigns uuid4 id, appends
    def list(self) -> list[Task]: ...                                # copy, oldest first

def get_task_store() -> TaskStore: ...                               # module-level singleton
```

## Contract

Content type `application/json`. No authentication (spec non-goal).

`POST /tasks`

- Request body: `{"title": string, "due_date": "YYYY-MM-DD" | null}`; `due_date` optional (absent or `null` both mean no due date); other fields ignored.
- `title`: required JSON string; surrounding whitespace is removed; the trimmed value must have 1 to 200 characters.
- `due_date`: a JSON string of the form `YYYY-MM-DD` that is a real calendar date (past dates accepted), or `null`.
- `201 Created` → `{"id": string, "title": string, "due_date": "YYYY-MM-DD" | null}` (AC-001.1, AC-001.2, AC-001.7). `id` is an opaque string unique within the running service.
- `422 Unprocessable Entity` → FastAPI's native validation body (AC-001.5, AC-001.6):

  ```json
  {"detail": [{"loc": ["body", "title"], "msg": "<text>", "type": "<pydantic error type>", "input": "<value>"}]}
  ```

  The offending field is named by the last element of `loc` (`"title"` or `"due_date"`). Tests assert on `loc`, not on `msg` or `type`. A missing or non-object body answers 422 with `loc` `["body"]`.

`GET /tasks`

- `200 OK` → JSON array of `Task` objects as above, in creation order (oldest first), unpaged (AC-001.3); `[]` when none exist (AC-001.4).

## Testing hook

Acceptance tests get an isolated, empty store per test by overriding the dependency:

```python
from taskboard46_api.main import app
from taskboard46_api.tasks.store import TaskStore, get_task_store

app.dependency_overrides[get_task_store] = lambda: store   # store = TaskStore(), shared across requests of one test
# ... and app.dependency_overrides.clear() afterwards
```

Smoke tests (AC-001.1 to AC-001.3) run against a shared deployed instance: they create titles `smoke-<uuid>` (marked `@pytest.mark.writes`) and check that their own tasks appear in `GET /tasks` in creation order, never that the list is exactly theirs.

## Data

In memory only: `list[Task]` per process; lost on restart, not shared between replicas (spec non-goal).
