# MCP setup (local development)

Install backend requirements and run `python mcp_server.py` from `backend/`. Configure `DRIFTWATCH_DB` to the same SQLite path as the REST backend, or set the same `DATABASE_URL` for PostgreSQL. Set `DRIFTWATCH_MCP_ORGANIZATION_ID` to the specific organization ID authorized for this local process; tools scope all reads and monitoring to that organization. This environment variable is not user authentication. The stdio server should only be launched by a trusted local client or OpenClaw Gateway and must not be exposed to untrusted agents.

Tools:

- `search_findings`, `search_evidence`, and `get_finding_evidence` read organization-scoped data. Evidence results include `source_url` so an agent can cite the original source.
- `run_intelligence_scan` runs the deterministic scanner.
- `run_monitoring_cycle` runs one monitoring cycle and can write findings, in-app routed assignments, owner labels, and audit events.
- `get_monitoring_status` reads the configured schedule and latest run.
- `list_routed_assignments` reads in-app stakeholder assignments.

Monitoring cycles use deterministic rules; no external AI is called. The optional scheduler is managed by DriftWatch's backend worker, not by MCP. Only an authenticated workspace administrator can enable the schedule or manage stakeholder routes in the app. Routing creates in-app records only; it does not deliver email, chat, or webhook notifications. Stakeholder destinations are configured labels/contact strings, not necessarily registered DriftWatch users.

An admin can import a small batch of public Apache Jira issues through the DriftWatch Evidence Library, or a Northstar demo visitor can load the fixed five-issue Kafka sample. Because the MCP server uses the same database, `search_evidence` can find those saved summaries and return their Jira links. MCP does not import Jira; private Jira, other providers and automatic source sync are not implemented.

## Validation

Smoke tests used disposable SQLite and PostgreSQL databases with synthetic organizations. The Python MCP client initialized the server, listed and called all seven tools, and verified evidence, finding, monitoring and assignment results; the cycle completed with six findings and five routed assignments. A real public Apache Jira sample was imported into a disposable Docker/PostgreSQL workspace, and MCP evidence search returned an imported issue with its source link. OpenClaw's CLI probe found all seven tools with no diagnostics, and an isolated, token-protected loopback Gateway passed its RPC health check. A Gateway-hosted agent turn was attempted but could not call a tool because no model was configured in that profile. Claude Code's MCP transport connected, but its agent turn was blocked by insufficient account credits; Copilot CLI successfully invoked the read-only monitoring-status tool. See [OPENCLAW_SETUP.md](OPENCLAW_SETUP.md) for the client-by-client results.
