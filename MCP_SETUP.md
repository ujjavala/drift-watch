# MCP setup (local development)

Install backend requirements and run `python mcp_server.py` from `backend/`. Configure `DRIFTWATCH_DB` to the same SQLite path as the REST backend, or set the same `DATABASE_URL` for PostgreSQL. Set `DRIFTWATCH_MCP_ORGANIZATION_ID` to the specific organization ID authorized for this local process; the tools filter findings and evidence by that ID. Do not treat this environment variable as user authentication or expose the process to untrusted agents.

Tools: `search_findings`, `search_evidence`, `get_finding_evidence`, and `run_intelligence_scan`. The scan tool writes findings and notifications through the shared application logic. Scans are deterministic heuristics; no external AI is called. Client configuration varies; see client-specific setup notes. No compatible Claude/Copilot client test was available in this build.
