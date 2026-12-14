# Project notes

## Tests need a real Postgres

The acceptance tests of spec 002 run against a real Postgres: Docker for testcontainers (`postgres:16-alpine`), or `TEST_DATABASE_URL` on runners without Docker. Neither available is a test error, not a skip. The default `client` fixture and the contract check use the in-memory `TaskStore` and need no database.
