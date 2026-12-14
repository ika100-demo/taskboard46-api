# Architecture decision records

| ADR | Decision |
|---|---|
| [001](001-postgres-driver-psycopg3.md) | Postgres access via psycopg 3 with psycopg_pool (sync), no ORM |
| [002](002-app-managed-schema.md) | The service creates its schema at startup with idempotent DDL under an advisory lock; a migration tool comes with the first non-additive change |
