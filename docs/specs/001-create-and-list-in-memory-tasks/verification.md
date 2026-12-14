# Verification — 001 Create and list in-memory tasks

**Result:** pass
**Commit:** ebd782a · **Base:** c33d6dc · **Trace:** 7/7 criteria named by tests

| Criterion | Verdict | Tests | Implementation | Notes |
|---|---|---|---|---|
| AC-001.1 | met | `tests/test_tasks_acceptance.py::test_ac_001_1_create_returns_task`, `::test_ac_001_1_ids_are_unique`, `tests/test_smoke_tasks.py::test_smoke_create_task_with_due_date` | `src/taskboard46_api/tasks/router.py:19`, `src/taskboard46_api/tasks/store.py:19` | asserts 201, non-empty string `id`, `title` "Buy milk", `due_date` "2027-01-31"; uniqueness over 5 creations; `id` is `uuid4` |
| AC-001.2 | met | `tests/test_tasks_acceptance.py::test_ac_001_2_missing_due_date_is_null`, `::test_ac_001_2_null_due_date_is_null`, `tests/test_smoke_tasks.py::test_smoke_create_task_without_due_date` | `src/taskboard46_api/tasks/models.py:21`, `src/taskboard46_api/tasks/models.py:26` | 201 and `due_date` is `None` for absent and explicit null |
| AC-001.3 | met | `tests/test_tasks_acceptance.py::test_ac_001_3_list_returns_created_oldest_first`, `tests/test_smoke_tasks.py::test_smoke_list_contains_created_in_order` | `src/taskboard46_api/tasks/router.py:27`, `src/taskboard46_api/tasks/store.py:25` | 200, list equals the three creation responses in order (decoded comparison); smoke filters to its own ids, as design.md requires |
| AC-001.4 | met | `tests/test_tasks_acceptance.py::test_ac_001_4_empty_list` | `src/taskboard46_api/tasks/store.py:15`, `src/taskboard46_api/tasks/router.py:27` | 200 and `== []`; fresh store via the `get_task_store` override from design.md |
| AC-001.5 | met | `tests/test_tasks_acceptance.py::test_ac_001_5_invalid_title_rejected` (missing, null, number, list, empty, whitespace, 201 chars, 201 chars padded), `::test_ac_001_5_title_of_200_chars_accepted` | `src/taskboard46_api/tasks/models.py:17` | 422, `["body","title"]` in `loc`, list still `[]` after each |
| AC-001.6 | met | `tests/test_tasks_acceptance.py::test_ac_001_6_invalid_due_date_rejected` ("31.01.2027", "2027-02-30", "tomorrow", "", "2027-13-01", 20270131, "2027-1-5") | `src/taskboard46_api/tasks/models.py:23` | 422, `["body","due_date"]` in `loc`, list still `[]`; regex plus `date.fromisoformat` rejects all three spec examples |
| AC-001.7 | met | `tests/test_tasks_acceptance.py::test_ac_001_7_title_is_trimmed` | `src/taskboard46_api/tasks/models.py:19` | returned and listed `title` both "Buy milk" |

## Non-goals

No durable storage, single-task read/update/delete, filtering/paging, authentication or time-zone handling was added. `main.py` only gains `include_router` (`src/taskboard46_api/main.py:27`); `/health`, `/ready`, `/ping`, `/metrics` unchanged. ✔

## Deviations from the plan

- `tests/test_tasks_acceptance.py` and `tests/test_smoke_tasks.py` are in no task's `files`: acceptable, they are the acceptance tests written red-first from the spec before t1/t2 (commits d4725ac, 5fa9725).
- `docs/specs/001-.../{spec,plan,design}.md` changed outside task files: acceptable, spec workflow artefacts (spec diff is the status change to `building`).
- Both tasks `done: true`. No contract differences: request/response shapes, 201/200, native FastAPI 422 with field in `loc`, `extra="ignore"`, `uuid4` ids, thread-locked insertion-ordered store, `task_created` log without title all match `design.md`.

## Contract

Matches `design.md`. No `contract/*.json` copy exists for this spec, so no shared-rule cases apply. ✔

## Notes

- `tests/test_smoke_tasks.py::test_smoke_list_tasks_is_an_array` (AC-001.3, read-only) only checks the body is a list; it is the read-only smoke check for staging/prod, and AC-001.3 is proven by the other two tests listed above.

## Mutation check (report only)

12 of 14 mutants of the changed code were caught by the acceptance tests (86 %; spec 152, report only).

Survived (a test that names the criterion would fail if it checked this):
- `src/taskboard46_api/tasks/models.py:19 1 → 2`
- `src/taskboard46_api/tasks/store.py:34 return value → None`
