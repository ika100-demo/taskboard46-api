---
spec_id: 002-persistent-tasks-in-postgres
title: Persistent tasks in Postgres
status: done
priority: P1
shape: service-python
parent: ika100-demo/taskboard46-gitops:001-persistent-tasks-in-postgres-and-task
---

# 002 — Persistent tasks in Postgres

## Problem

The Task API of taskboard46 keeps its tasks in memory: every restart or redeploy of the API loses all tasks, and two API instances would each see different tasks. The web UI exists but shows nothing yet, so people can reach tasks only by calling the API by hand. Now that the API can create and list tasks, keeping them in a database and giving people a page to see and create them turns the system into something usable.

## System context

Slice of the system plan `001-persistent-tasks-in-postgres-and-task` in `ika100-demo/taskboard46-gitops` for `taskboard46-api` (service-python). The system criteria and the contract below are binding: every criterion of this spec implements one of them and names it: `(system AC-<NNN>.<n>)`.

### System criteria

- **AC-001.1** Given tasks were created through `POST /tasks` of the Task API, when every API instance is restarted or replaced by a redeploy, then `GET /tasks` still returns every one of them with the same `id`, `title` and `due_date`, oldest first.
- **AC-001.2** Given the Task API runs with 2 instances, when a task is created through one request, then every following `GET /tasks`, whichever instance answers it, includes that task.
- **AC-001.3** Given the database cannot be reached, when a client sends `POST /tasks` or `GET /tasks`, then the response is 503 with a JSON body holding a `detail` message, no task is created, and the API's readiness check reports not ready until the database is reachable again; afterwards both requests work again without a restart.
- **AC-001.6** Given the start page of the web UI, when a person enters a title of 1 to 200 characters and, optionally, picks a due date and submits the form, then the new task appears in the list without reloading the page by hand, the form is cleared, and `GET /tasks` of the Task API returns the task with the same title and due date.

### Contract

The Task API (`taskboard46-api`) is JSON over HTTP; in the cluster the web UI reaches it at `http://taskboard46-api` (env `TASKBOARD46_API_URL`). The format is the one of the API's spec `001-create-and-list-in-memory-tasks`, unchanged; new is only the 503 answer and the readiness behaviour.

**Task object:** `{"id": string, "title": string, "due_date": string | null}`; `id` is opaque and unique, `title` is the trimmed title (1 to 200 characters), `due_date` is a calendar date `YYYY-MM-DD` or `null`.

| Call | Request | Answers |
|---|---|---|
| `POST /tasks` | JSON `{"title": string, "due_date": "YYYY-MM-DD" \| null}` (`due_date` optional; other fields ignored) | 201 with the created task object; 422 on invalid input (see Errors); 503 when the database cannot be reached |
| `GET /tasks` | none | 200 with a JSON array of every task object, oldest first (by stored creation order), `[]` when there are none; 503 when the database cannot be reached |
| `GET /ready` | none | 200 `{"status": "ready"}` when the database answers; 503 when it does not (Kubernetes readiness probe) |
| `GET /health` | none | 200 always while the process runs (liveness; never depends on the database) |

**503 body:** `{"detail": "Task storage is unavailable. Please try again later."}` (`detail` is a string here, unlike the 422 list). No task is stored when 503 is answered.

**Web UI side:** the Next.js server makes both calls; the browser talks only to the web UI. After a 201 the web UI shows the list including the new task (from the 201 body or a fresh `GET /tasks`) without a manual reload. Events: none.

### Rules

```yaml
rules:
  - id: title-required
    endpoint: POST /tasks
    field: title
    kind: required
    value: true
    code: missing
    provider: taskboard46-api
    consumers: [taskboard46-web]
  - id: title-min
    endpoint: POST /tasks
    field: title
    kind: min_length
    value: 1
    code: string_too_short
    provider: taskboard46-api
    consumers: [taskboard46-web]
  - id: title-max
    endpoint: POST /tasks
    field: title
    kind: max_length
    value: 200
    code: string_too_long
    provider: taskboard46-api
    consumers: [taskboard46-web]
```

Lengths count after trimming surrounding whitespace: a title of only whitespace violates `title-min`. `due_date` must be a calendar date `YYYY-MM-DD` (422 naming `due_date` otherwise); the web UI sends it only from the browser's date input, so it checks no format of its own.

### Errors

`service-python` provider:

```yaml
errors:
  status: 422
  body: {list: detail, field: loc, rule: type, message: msg}
  unlisted: {message: "The task could not be saved. Please try again."}
  shown: {taskboard46-web: fixed}
```

The web UI shows the spec's fixed texts (A7): a 422 whose `detail` entry has a `loc` ending in `title` shows `Title must be 1 to 200 characters` at the title field. Every other answer the contract does not list for the call (a 422 naming another field, 503, any other 4xx or 5xx, a body that is not the expected JSON, no connection, a timeout) is treated as failure: on `POST /tasks` the form shows `The task could not be saved. Please try again.` and keeps the entered values; on `GET /tasks` the start page shows `Tasks could not be loaded. Please try again later.`. The web UI logs the status and the call, never the task title.

### Timeouts

- Web UI to `GET /tasks`: 5 seconds, no retry; a timeout or a refused connection (for example both API replicas not ready, so the Service has no endpoints) shows `Tasks could not be loaded. Please try again later.`.
- Web UI to `POST /tasks`: 5 seconds, no retry (a retry could create the task twice); a timeout shows `The task could not be saved. Please try again.` and keeps the values.
- API to Postgres: connect timeout 3 seconds, statement timeout 3 seconds; a failed or timed-out database call answers 503 within 6 seconds. Connections are taken from a pool that reconnects by itself, so the API recovers without a restart once the database is back.
- `GET /ready`: checks the database with a 1 second timeout and answers 503 when it fails; `GET /health` never touches the database, so an outage takes the pods out of the Service but never restarts them.

### Contract rules

Copy: `contract/001-persistent-tasks-in-postgres-and-task.json`, from plan `001-persistent-tasks-in-postgres-and-task` at `ika100-demo/taskboard46-gitops@68c80d8`. The repo's contract check reads it.

| Rule | Endpoint | Field | Kind | Value | Status | Code | Role |
|---|---|---|---|---|---|---|---|
| title-max | POST /tasks | title | max_length | 200 | 422 | string_too_long | provider |
| title-min | POST /tasks | title | min_length | 1 | 422 | string_too_short | provider |
| title-required | POST /tasks | title | required | True | 422 | missing | provider |

Errors: status 422; body `detail[]` of objects with `loc`, `type`, `msg`; the message shown: the provider's message at the field; responses the contract does not list: show "The task could not be saved. Please try again.".

### Provided by the system

The gitops part of this plan wires these for this repo; rely on them, do not ask for them again:

- resource `postgres`: env `DATABASE_URL`, `PGHOST`, `PGPORT`, `PGDATABASE`, `PGUSER`, `PGPASSWORD`
- replicas `2` in `dev`

### Notes for this repo

Connection settings come only from `DATABASE_URL` (the gitops entry injects it with `uses: [postgres]`); tests run against a real Postgres.
The request, response and 422 formats of spec 001-create-and-list-in-memory-tasks stay unchanged.
Oldest first means by a stored creation order (a sequence or creation timestamp plus sequence), not by `id`.

## Stories

<!-- As a <persona>, I want <goal>, so that <benefit>. -->

## Acceptance criteria

- **AC-002.1** Given a reachable Postgres database named by `DATABASE_URL` that holds no tasks table, when the service starts, then it creates its schema itself, `GET /ready` answers 200 and `GET /tasks` answers 200 with `[]` (system AC-001.1) (replaces AC-001.4)
- **AC-002.2** Given tasks were created through `POST /tasks`, when the service process is stopped and a new one is started on the same database, then `GET /tasks` answers 200 with every one of them with the same `id`, `title` and `due_date`, oldest first (system AC-001.1)
- **AC-002.3** Given two service instances on the same database, when a task is created through `POST /tasks` of one of them, then `GET /tasks` of either instance includes it, and the list of both is the same, oldest first (system AC-001.2)
- **AC-002.4** Given a `POST /tasks` with `{"title": "Buy milk", "due_date": "2027-01-31"}` was answered 201, when `GET /tasks` follows on any instance, then it holds a task with that `id`, `title` `"Buy milk"` and `due_date` `"2027-01-31"` (system AC-001.6)
- **AC-002.5** Given the database cannot be reached, when a client sends `POST /tasks` or `GET /tasks`, then the response is 503 with JSON `{"detail": "Task storage is unavailable. Please try again later."}` within 6 seconds, and no task is stored (system AC-001.3)
- **AC-002.6** Given the database cannot be reached, when `GET /ready` is called, then it answers 503 while `GET /health` keeps answering 200 (system AC-001.3)
- **AC-002.7** Given the database was unreachable and is reachable again, when `GET /ready`, `POST /tasks` and `GET /tasks` are called without restarting the service, then they answer 200, 201 and 200 (system AC-001.3)

## Non-goals

## Assumptions

<!-- Spec 149: decisions taken by default, approved with the spec. One bullet each: - **A1** <the decision> (other option: <…>; affects AC-…). A revised one is struck through (~~…~~), never deleted. -->

## Open questions

<!-- Only what may not be decided by default (spec 149): security or access, money, destroying or migrating data, or a request too ambiguous to build. Approval is refused while any is open. Strike answered ones (~~…~~) and fold the answer into the criteria. -->

<!-- Priority levels (spec 196) for the product-manager's PRIORITY line: P0 an outage, data loss, a security problem, or something that blocks all other work; P1 a normal bug or feature; the fallback when nothing signals urgency; P2 cosmetic, a convenience, or something with an easy workaround. A reason is "P<n>: <phrase>", one of: P0: outage, data loss, security problem, blocks all other work; P1: normal bug or feature; P2: cosmetic, convenience, easy workaround. -->

## Changelog

- 2026-12-14 created from the system plan, with its criteria (spec 147)
- 2026-12-14 approved
- 2026-12-14 building
- 2026-12-14 done
