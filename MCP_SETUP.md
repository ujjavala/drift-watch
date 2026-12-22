# MCP setup (local development)

Install backend requirements and run `python mcp_server.py` from `backend/`. Configure `DRIFTWATCH_DB` to the same SQLite path as the REST backend, or set the same `DATABASE_URL` for PostgreSQL. Set `DRIFTWATCH_MCP_ORGANIZATION_ID` to the specific organization ID authorized for this local process; tools scope all reads and monitoring to that organization. This environment variable is not user authentication. The stdio server should only be launched by a trusted local client or OpenClaw Gateway and must not be exposed to untrusted agents.

Tools:

- `search_findings`, `search_evidence`, and `get_finding_evidence` read organization-scoped data. Evidence results include `source_url` so an agent can cite the original source.
- `run_intelligence_scan` runs the deterministic scanner.
- `run_monitoring_cycle` runs one monitoring cycle and can write findings, in-app routed assignments, owner labels, and audit events.
- `get_monitoring_status` reads the configured schedule and latest run.
- `list_recent_finding_events` reads finding audit activity for a bounded time window (maximum 720 hours and 100 events), including reopen events; it does not modify findings.
- `list_routed_assignments` reads in-app stakeholder assignments.
- `list_dismissal_feedback` reads categorized finding-dismissal reasons and whether each still matches the current evidence-state hash.
- `summarize_dismissal_feedback` aggregates dismissal events by category, finding type, and whether the evidence state has since changed.

The MCP server exposes ten tools. Monitoring cycles use deterministic rules; no external AI is called. Run results include the number of dismissed signals suppressed. The optional scheduler is managed by DriftWatch's backend worker, not by MCP. Only an authenticated workspace administrator can enable the schedule or manage stakeholder routes in the app. Routing creates in-app records only; it does not deliver email, chat, or webhook notifications. Stakeholder destinations are configured labels/contact strings, not necessarily registered DriftWatch users. Feedback and recent-event tools are read-only; OpenClaw can propose rule improvements but cannot edit rules or finding state.

An admin can import a small batch of public Apache Jira issues through the DriftWatch Evidence Library, or a Northstar demo visitor can load the fixed five-issue Kafka sample. Because the MCP server uses the same database, `search_evidence` can find those saved summaries and return their Jira links. MCP does not import Jira; private Jira, other providers and automatic source sync are not implemented.

## Validation

Earlier smoke tests used disposable SQLite and PostgreSQL databases with synthetic organizations and verified the original seven tools through a Python MCP client and OpenClaw's CLI probe. The current workflow regression verifies ten registered tools and exercises dismissal-feedback and recent-event functions, including tenant isolation. An isolated OpenClaw profile configured for the repository discovered all five skills; the expanded ten-tool inventory has not yet been re-probed through stdio. A real public Apache Jira sample was imported into a disposable Docker/PostgreSQL workspace, and MCP evidence search returned an imported issue with its source link. An isolated, token-protected loopback Gateway passed its RPC health check, but no model was configured; radar execution and vision-based diagram review remain unverified end-to-end. Claude Code's MCP transport connected, but its agent turn was blocked by insufficient account credits; Copilot CLI successfully invoked the read-only monitoring-status tool. See [OPENCLAW_SETUP.md](OPENCLAW_SETUP.md) for client-by-client results.
