# Architecture

React/Vite single-page client → FastAPI REST API → shared SQLAlchemy services → SQLite (local MVP). `backend/main.py` owns persistence, deterministic intelligence rules, REST operations, evidence association and audit events. `backend/mcp_server.py` exposes read-only search/context and scan tools using those same services. MCP does not contain a second intelligence engine.

Demo scans use explicit deterministic keyword/rule checks, retain links to original evidence, and separate confidence from severity. Duplicate findings are updated rather than multiplied; resolved/dismissed findings remain unchanged by scans. SQLite is chosen for zero-setup local execution, not as the requested production PostgreSQL/pgvector architecture.

Production evolution requires tenant-scoped auth and access checks, PostgreSQL migrations, async ingestion/jobs, protected MCP transport, provider abstraction, permission-aware retrieval, notification adapters and integration-specific sync. No production security claim is made.
