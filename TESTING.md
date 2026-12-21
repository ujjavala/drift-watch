# Testing

Backend workflow tests cover registration/login, logout revocation, CSRF, tenant isolation, no-credentials demo entry, demo loading/reset preservation, attributed evidence uploads, evidence-driven scans, customer-created teams/initiatives/dependencies/decisions, finding actions, decision-conflict resolution, audit records and notification behavior.

From the repository root, run `cd backend && .venv/bin/python -m pytest -q` after installing backend requirements. The current suite has seven workflow tests; it is a useful baseline, not comprehensive production coverage.

Run `npm run build` for frontend TypeScript checking and a production Vite build. There is no dedicated frontend unit or browser end-to-end suite yet. Compose syntax can be checked with `docker compose --env-file .env.example config --quiet`; the Docker daemon is required to build or run containers.
