# Testing

Backend workflow tests cover registration/login, logout revocation, CSRF, tenant isolation, no-credentials demo entry, demo loading/reset preservation, attributed evidence uploads, evidence-driven scans, customer-created teams/initiatives/dependencies/decisions, finding actions, decision-conflict resolution, audit records, notifications, and public Jira import authorization, idempotency, tenant scope, MCP source links, and the fixed Jira demo's access and reset behavior.

From the repository root, run `cd backend && .venv/bin/python -m pytest -q` after installing backend requirements. The current suite has eleven workflow tests; it is a useful baseline, not comprehensive production coverage. Tests use a temporary SQLite database when `DATABASE_URL` is unset. In Docker, run `docker compose exec -T backend env -u DATABASE_URL -u DRIFTWATCH_DB python -m pytest -q` so tests create their temporary SQLite database instead of writing to the Compose PostgreSQL database.

Run `npm run build` for frontend TypeScript checking and a production Vite build. `npm test` runs three Evidence Library component tests for the admin import, demo-only Jira loader and their source links; there is no browser end-to-end test suite yet. The current jsdom/Undici test dependency requires Node.js 22.19 or newer. In this validation, the host had Node.js 22.12, so Vitest could not start there; the frontend tests passed in the Docker Node 22 build stage. Compose syntax can be checked with `docker compose --env-file .env.example config --quiet`; the Docker daemon is required to build or run containers.

## Integration smoke tests

The integration checks used disposable SQLite and PostgreSQL databases and synthetic organizations:

- A direct Python MCP client initialized the stdio server and called all seven tools. Evidence/search assertions passed; the monitoring cycle completed with six findings and five routed assignments.
- OpenClaw 2026.12.17 MCP doctor/probe passed and discovered all seven tools; both repository skills were listed as eligible. An isolated, token-protected loopback Gateway passed its RPC health check. A Gateway-hosted agent turn was attempted but stopped before inference because its profile had no model configured.
- Claude Code 2.1.71 connected to the MCP server; its agent turn was blocked before inference by insufficient account credits. Copilot CLI 1.0.3 invoked the read-only monitoring-status tool successfully.
- Docker validation: the backend and web images built, then isolated Compose stacks started PostgreSQL, the API, monitoring worker and web server on loopback-only ports. The backend workflow suite passed in the container (11 passed, 1 Starlette/httpx deprecation warning); the frontend production build and three component tests passed in Docker's Node 22 stage.
- Public Jira import: a synthetic admin used the Docker-hosted API to import three live Apache Kafka issues without credentials. The response reported three created records and `write_back: false`; the evidence API returned three linked Jira records. MCP evidence search against the same PostgreSQL database returned an imported issue with its original Jira URL.
- Demo Jira sample: a fresh no-login Northstar workspace loaded five live Kafka issues from Apache's public Jira API. The evidence response included five issue URLs, and `/api/demo/reset` removed those Jira records without removing the Northstar sample. The browser screenshot workflow also captured the updated Jira Evidence Library view.
- External source scope: the Jira check validates only a bounded, anonymous read from the public Apache Jira instance. It does not validate private Jira, other Jira instances, automatic sync, or any Slack, Teams or GitHub connector.
- Other regression checks: a fresh Alembic SQLite upgrade chain and `git diff --check` passed. The isolated Docker stack and its test database were removed after validation.

These client checks are manual smoke tests, not CI coverage. There is no browser end-to-end suite, and the failed model turns do not verify agent-driven tool use for OpenClaw or Claude. OpenClaw can search Jira evidence after an admin imports it or a visitor loads the Northstar sample, but the importer is not exposed as an MCP tool.
