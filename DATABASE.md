# Database

SQLAlchemy 2 models cover organizations, users, server-side auth sessions, teams, initiatives, evidence, findings, audit events, notifications and monitoring records. Organization IDs scope customer records. Evidence stores source URLs and content hashes; the bounded public Jira import uses the issue URL and hash to update or skip an existing record within that organization.

## Environments

- Local backend defaults to SQLite at `DRIFTWATCH_DB` (default `backend/data/driftwatch.db`) and can initialize/adopt the development schema automatically.
- Docker Compose uses PostgreSQL 16 with a named persistent volume and `DATABASE_URL`.
- Tests create a temporary isolated SQLite database; retain this isolation.

## Migrations and release caution

Alembic runs before the Compose backend starts and development-only schema initialization can be disabled with `DRIFTWATCH_SKIP_INIT=1`. The current `0001_initial` is a bootstrap migration that calls current SQLAlchemy metadata; it is **not an immutable, reviewed upgrade path** for deployed databases. Its downgrade is intentionally disabled to avoid deleting customer data. Before production, replace it with explicit, versioned Alembic operations, add tested incremental migrations and rollback/forward-recovery guidance, and validate backup/restore and tenant data-retention procedures.
