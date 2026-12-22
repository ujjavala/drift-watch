# OpenClaw integration

DriftWatch now includes an OpenClaw-ready local stdio MCP server, organization-scoped monitoring and feedback tools, five repository skills, and an admin-controlled scheduled-monitoring worker. OpenClaw is optional: the web app and scheduler work without it.

## What is delivered

- The backend can run a monitoring cycle for one organization, persist run history, and route active findings to configured stakeholders as in-app assignments.
- An optional worker polls enabled schedules. In Docker Compose it runs as the `monitor` service; local deployments can run `backend/monitor_worker.py` beside the API.
- OpenClaw can call `run_monitoring_cycle`, `get_monitoring_status`, and `list_routed_assignments` through the DriftWatch MCP server.
- OpenClaw can inspect categorized dismissal feedback and aggregate patterns with read-only tools. Exact unchanged candidates remain suppressed; materially changed candidates reopen. OpenClaw cannot change scan rules or finding state.
- After a workspace admin imports public Apache Jira issues—or a visitor loads the Kafka sample in the Northstar demo—OpenClaw can find them with `search_evidence` and see each original issue link.
- Five OpenClaw AgentSkills are included under `skills/`: `driftwatch-monitor`, `driftwatch-routing`, `driftwatch-feedback`, `driftwatch-radar`, and `driftwatch-diagram-review`.
- `driftwatch-radar` combines recent finding events, current findings, monitoring status, unread assignments, and dismissal trends into a read-only report. It does not start scans or schedule reports.
- `driftwatch-diagram-review` compares a diagram attached in the OpenClaw conversation with saved text evidence. It requires a vision-capable configured model; the image is not uploaded to or retained by DriftWatch, and the skill does not create findings or alter records.

Jira importing is done through the DriftWatch web app, not an MCP tool. The admin path is authenticated; the demo path is fixed to five public Kafka issues and works only in the non-production sample workspace. Neither connects to private Jira or runs an automatic sync. Routing does not send email, chat messages, webhooks, or other external notifications. A recipient is a configured stakeholder label/contact, not proof of a registered DriftWatch account or message delivery. The scanner uses deterministic rules over stored evidence; findings need human review.

## Connect OpenClaw

Run the MCP server on the OpenClaw Gateway host. The server and REST API must point at the same database, and `DRIFTWATCH_MCP_ORGANIZATION_ID` must be the exact organization authorized for this local process. For SQLite, from the repository root:

```sh
openclaw mcp add driftwatch \
	--command "$PWD/backend/.venv/bin/python" \
	--arg mcp_server.py \
	--cwd "$PWD/backend" \
	--env "DRIFTWATCH_DB=$PWD/backend/data/driftwatch-local.db" \
	--env "DRIFTWATCH_MCP_ORGANIZATION_ID=<authorized-organization-id>"
openclaw mcp doctor driftwatch --probe
openclaw mcp probe driftwatch
```

Replace the sample database path with the same path used by the API, and replace the organization placeholder with the intended tenant ID. If the Gateway is already running, use the Control UI's Settings → MCP form, or save the server without probing and run the live probe afterward. OpenClaw's MCP settings are managed by its Gateway; do not copy credentials into this repository.

For a local SQLite database, you can list organization IDs with `sqlite3 backend/data/driftwatch-local.db 'SELECT id, name FROM organizations;'`; select only the organization you are authorized to access. Use the same database file for the API, MCP server and scheduler.

For PostgreSQL, pass the same `DATABASE_URL` used by the API to the MCP process instead of `DRIFTWATCH_DB`. The database credentials and organization ID must remain local, and the MCP process must only be available to a trusted OpenClaw Gateway. This stdio server has no client authentication; do not expose it to untrusted users or agents.

In local development, start the scheduled worker from `backend/` with the same database environment as the API by running `.venv/bin/python monitor_worker.py`. In Compose, the `monitor` service runs this worker for you. The worker polls every 30 seconds by default (minimum five seconds); individual organization schedules are still disabled until an admin enables them in DriftWatch's Monitoring page.

## Skills and actual verification

When the repository is the OpenClaw workspace, its `skills/` directory is a workspace skill root. Start a new session or refresh skills after changing them and verify discovery with `openclaw skills list`. Try `/driftwatch-radar` for a weekly summary or `/driftwatch-diagram-review` with a sanitized, chat-attached architecture diagram and a vision-capable model. The diagram skill pauses for confirmation before processing potentially sensitive imagery and never persists the image. Keep tool access limited to trusted sessions.

### Local smoke-test results

Application and MCP checks used a disposable SQLite database and synthetic organization, not customer data.

- **MCP tools:** A Python MCP client previously validated the original seven tools. The current workflow regression verifies that ten tools are registered and directly exercises the new dismissal-feedback and recent-finding-events functions, including organization scoping. The expanded ten-tool inventory has not yet been re-probed through the MCP transport.
- **Public Jira evidence:** The isolated Docker/PostgreSQL app imported three live Apache Kafka issues without credentials. A search through the shared MCP evidence implementation returned an imported issue and its public Jira URL.
- **OpenClaw skills:** An isolated OpenClaw 2026.12.17 profile configured to use this repository as its workspace discovered all five DriftWatch skills. This verifies skill discovery, not model execution.
- **OpenClaw CLI and Gateway:** The prior `openclaw mcp doctor driftwatch --probe` reported `driftwatch: ok`; its earlier probe found the original seven tools. The expanded ten-tool stdio inventory has not yet been re-probed. An isolated Gateway's authenticated loopback health check passed, but no model was configured, so radar execution and vision-based diagram review remain unverified end-to-end.
- **Claude Code:** `claude mcp list` reported the DriftWatch server connected. An agent turn was attempted but stopped before inference because the account reported insufficient credits.
- **Copilot CLI:** A real read-only agent turn invoked `driftwatch-get_monitoring_status` and returned `enabled: false`, `interval_minutes: 60`.

These are local smoke tests, not production-readiness or external notification tests.

See [MCP_SETUP.md](MCP_SETUP.md) for the local server boundary and tool inventory, and [README.md](README.md) for the product workflows.
