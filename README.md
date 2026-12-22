# DriftWatch

**Detect the drift before it becomes a blocker.** DriftWatch is an evidence-backed organisational intelligence application for teams and initiatives.

## Run locally

Requirements: Python 3.13 (3.10+ may work but is not the validated runtime), Node.js 20+ to run the app. Running the current Vitest suite requires Node.js 22.19+ because of its jsdom/Undici dependency.

1. Backend: from `backend/`, create/activate a virtual environment, install `requirements.txt`, then run `uvicorn main:app --reload`.
2. Frontend: from the repository root, run `npm install` and `npm run dev` in another terminal.
3. Open http://localhost:5173. API docs: http://localhost:8000/docs.

Or use Docker Compose with a local `.env` based on `.env.example`, replacing all placeholder secrets before use; then run `docker compose up --build` and open http://localhost:3000. Compose uses persistent PostgreSQL storage. Do not expose this local setup publicly.

## Open the app without signing in

On first visit, DriftWatch opens an isolated Northstar sample workspace automatically—no login or registration is required. The dashboard's quick tour points to findings, dependencies and evidence upload. The sample is ready to explore and its findings are already generated. To keep your own workspace, choose **Create one** from the welcome screen instead. Demo records use the same workflows as customer-entered data; resetting the sample removes only demo-owned records.

## Working workflows

- Tenant-scoped registration and login, secure session cookies, CSRF checks and server-side logout revocation.
- Create teams and initiatives, update initiative ownership/status, and upload attributed TXT/Markdown evidence.
- Load five public Apache Kafka issues in the no-login Northstar demo, or import a small batch from a public Apache Jira project as an authenticated admin; both paths are read-only and preserve issue links.
- Track initiative-to-initiative dependencies and manage their owner, due date and delivery status.
- Record decisions linked to initiatives or evidence; conflicting accepted decisions are flagged on a scan.
- Run deterministic heuristic checks for cross-team overlap, capability reuse, commitment drift, architecture divergence, dependency risk, decision conflicts and selected security-approval gaps.
- Review linked evidence, acknowledge/investigate/resolve/dismiss or assign findings, and inspect the workspace audit log.
- Record a dismissal category and reason; unchanged candidate fingerprints stay suppressed, while materially changed signals reopen. OpenClaw can review feedback patterns through read-only, tenant-scoped tools but cannot change rules or finding state.
- Review in-app notifications and acknowledge or dismiss them with a reason.
- Query tenant-scoped findings, evidence and scan data through the local MCP server; evidence search includes source links for OpenClaw.
- Use OpenClaw's read-only `driftwatch-radar` skill to summarize recent finding events, monitoring status, assignments and dismissal trends. The `driftwatch-diagram-review` skill can compare a chat-attached diagram with saved text evidence when the configured model supports image input; it does not save the image or change DriftWatch records.
- Configure an admin-controlled monitoring schedule, inspect run history, and manually run a monitoring cycle.
- Configure exact-team stakeholder routes and create auditable in-app assignments during monitoring; no external messages are sent.
- Optional Chrome on-device Prompt API assistance suggests dismissal categories; if unavailable, an authenticated backend fallback classifies conservatively. Suggestions require human confirmation and never dismiss findings or change rules automatically.

The scanner is heuristic, not an AI model or a fully inferred organisational knowledge graph. Dependency links are entered by users; findings require human review. The only external source currently imported is a small, manual, read-only sample from public Apache Jira; private Jira, Slack, Teams, GitHub and other provider connectors, PDF/DOCX extraction, audio analysis, persistent image ingestion, email/push delivery and background source ingestion are not implemented. OpenClaw's diagram-review skill is a separate, read-only model-assisted review of an image attached in chat; it does not make the deterministic scanner multimodal. Scheduled monitoring is available through the optional backend worker. OpenClaw AgentSkills and setup instructions are in [OPENCLAW_SETUP.md](OPENCLAW_SETUP.md). See [INTEGRATIONS.md](INTEGRATIONS.md) for integration status.

## Readiness

This is an actively developed product foundation, **not yet production-ready**. See [SECURITY.md](SECURITY.md) for specific release blockers, [DATABASE.md](DATABASE.md) for migration limitations, and [TESTING.md](TESTING.md) for current validation coverage. Do not load sensitive or production data until security, migration, operational and recovery controls have been independently reviewed.

See [ARCHITECTURE.md](ARCHITECTURE.md), [DEMO_GUIDE.md](DEMO_GUIDE.md), [API.md](API.md), [MCP_SETUP.md](MCP_SETUP.md), [OPENCLAW_SETUP.md](OPENCLAW_SETUP.md), and [TESTING.md](TESTING.md).
