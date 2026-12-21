# DriftWatch workspace notes

- Frontend: React/TypeScript/Vite in `src/`.
- Backend: FastAPI/SQLAlchemy in `backend/`; keep REST and MCP on shared services.
- Local database is SQLite and demo rules are deterministic. The only source import is a bounded, read-only sample from public Apache Jira; do not claim private Jira or other unsupported integrations are live.
- Do not use the exact filename `styles.css`.
