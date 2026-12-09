# PostgreSQL database integration

Auto Engine includes an optional PostgreSQL adapter. It is not connected until runtime configuration is supplied and an approved connection check succeeds.

## Runtime configuration

Set these as deployment/runtime secrets; do not put credentials in project prompts or source control:

- `AUTO_ENGINE_DATABASE_URL`: PostgreSQL connection URL.
- `AUTO_ENGINE_DATABASE_ALLOWED_TABLES`: comma-separated table allowlist, for example `customers,orders`.

Install the optional driver from `requirements-database.txt` (`psycopg[binary]`). Use a database account with only the minimum permissions required by the project. Prefer a dedicated account and database/schema for each client.

## Supported operations

- `prepare`: local preparation; no connection.
- `test_connection`: verifies the configured connection with `SELECT 1`.
- `list_tables`: reports the configured table allowlist.
- `select`: bounded reads with equality filters and parameterized values.
- `insert` and `update`: parameterized writes with returned rows.

Every database tool operation is approval-gated. Writes commit only after a returned record; failures roll back. Caller-supplied SQL, arbitrary schema changes, deletes, and tables outside the allowlist are not supported. Reads are limited to 500 rows and 50 selected/value columns.

A configured URL alone does not make the capability production-ready. The adapter marks it ready only after an approved `test_connection` succeeds. No live database credentials are included in this repository.
