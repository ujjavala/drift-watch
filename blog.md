*This is a submission for the [OpenClaw Challenge: Round 2](https://dev.to/challenges/openclaw-2026-12-16).* 

# DriftWatch: Giving AI Agents an Organisational Radar

A team is building a notification service. Another team may be building something similar. A third team depends on an API that could be late.

Each team may be doing good work. The risk is that nobody can see how all the plans fit together. Teams may repeat work, miss a dependency, or discover a delay too late.

**DriftWatch** is a way to make those connections easier to see. It brings written evidence from across teams into one place, points out possible risks, and shows the evidence behind each one. The goal is to help people talk about problems earlier—not to make decisions for them.

## What it does

The longer-term idea is to connect information from planning tools, conversations, meeting notes, design documents and engineering work. That could help teams spot repeated work, changing plans, risky dependencies, conflicting decisions and missing approvals.

The current version is a smaller working application. People can upload text or Markdown files, add teams and projects, and record dependencies and decisions. The no-login Northstar demo can also load five real issues from Apache's public Kafka Jira project. A signed-in admin can import five issues at a time from another public Apache Jira project. Both options are read-only: they need no Jira credentials and never write back to Jira. DriftWatch does not connect to private Jira, Slack, Teams, GitHub or other services, and its scanner does not use an AI model to read documents. The separate OpenClaw diagram-review skill can compare an image attached in chat with saved text evidence when the configured model supports images; it does not store the image or create findings.

Today, DriftWatch can point out:

1. **Work that may overlap** — two teams have written about similar work.
2. **A plan that may have changed** — dates or delivery statements do not appear to match.
3. **A possible missing security approval** — a document mentions sensitive data but no approval was found.
4. **Different technical choices** — related documents describe different ways to handle sign-in.
5. **A risky dependency** — a recorded dependency is marked at risk, blocked, or past its target date.
6. **Conflicting decisions** — two different choices are marked as accepted for the same topic.
7. **Something another team may be able to reuse** — similar work includes clear language about reuse.

These are clues for people to check, not final answers. Each finding links to the source information so a person can see why it appeared. The rules are kept simple and visible so people can repeat the demo and understand its limits.

## A usable application, not just seeded demo findings

The first time you open DriftWatch locally, it creates a separate Northstar sample workspace for you. You can look around without signing in, and a short tour shows the main screens. You can also create an account and your own workspace, add teams and projects, upload evidence, run a scan and review its findings. The no-login sample is only for local development; a live service requires an account. Sample data uses the same storage and API as other workspace data, but stays in its own workspace.

The implemented screens cover:

- Create an account, sign in and sign out.
- View a workspace summary, load sample records, upload files and run a scan.
- Search and filter findings, then open a finding to see more detail.
- View possible overlap, changing plans, engineering issues and security concerns.
- Add teams and projects, and update project owners and status.
- Upload TXT and Markdown files with details about the team, project, author and source.
- Let visitors add five public Kafka Jira issues to the Northstar demo, or let an admin import five issues from another public Apache Jira project. Each record keeps its issue link so people and OpenClaw can check the original.
- Record dependencies and decisions, then update or remove them.
- Review an audit log and acknowledge, investigate, resolve or assign findings. Dismissals capture a category and reason; Chrome on-device AI can suggest the category first, with a backend fallback for unsupported browsers. Unchanged signals stay suppressed, while materially changed candidates reopen.
- Review in-app notifications and record why one was dismissed.
- Let an admin schedule checks and send matching findings to team contacts as in-app assignments. The app records these actions for later review.
- Ask OpenClaw for a read-only weekly radar of recent finding changes, monitoring status, in-app assignments, and dismissal trends.
- Attach an architecture diagram in OpenClaw for a read-only comparison with saved text evidence; image review depends on a vision-capable model and does not import the image into DriftWatch.

### Screens from the local sample workspace

These screenshots come from the running app. Northstar records are fictional; the Jira view shows a bounded sample of public Apache Kafka issues as they appeared when captured. They show what works locally, not design mockups.

**Overview and quick tour**

![DriftWatch overview showing the sample workspace quick tour, findings, organisational pulse and workflow shortcuts](https://raw.githubusercontent.com/ujjavala/drift-watch/main/blog-media/overview.png)

**Evidence-backed finding details**

![Finding detail drawer with confidence, affected teams, related initiatives, recommended next steps and linked source evidence](https://raw.githubusercontent.com/ujjavala/drift-watch/main/blog-media/finding-detail.png)

**Teams and initiatives**

![Teams and initiatives management screen showing the sample organisation, initiative owners, team links and statuses](https://raw.githubusercontent.com/ujjavala/drift-watch/main/blog-media/teams-initiatives.png)

**Evidence library**

![Evidence library showing uploaded sample documents and their source content](https://raw.githubusercontent.com/ujjavala/drift-watch/main/blog-media/evidence-library.png)

**Public Kafka Jira sample**

![Northstar Evidence Library showing public Apache Kafka Jira issues with links to their original Jira pages](https://raw.githubusercontent.com/ujjavala/drift-watch/main/blog-media/jira-demo.png)

**Recorded dependencies**

![Dependency register showing the at-risk Customer Hub dependency on Messaging Foundation](https://raw.githubusercontent.com/ujjavala/drift-watch/main/blog-media/dependencies.png)

**Decision register**

![Decision register showing two accepted Customer Vault authentication decisions with different recorded approaches](https://raw.githubusercontent.com/ujjavala/drift-watch/main/blog-media/decisions.png)

**In-app notifications**

![In-app notifications for the sample findings, including an acknowledged item and available acknowledge or dismiss actions](https://raw.githubusercontent.com/ujjavala/drift-watch/main/blog-media/notifications.png)

**Auditable finding actions**

![Audit log showing the finding acknowledgment recorded for the sample workspace](https://raw.githubusercontent.com/ujjavala/drift-watch/main/blog-media/audit-log.png)

People enter dependencies themselves; DriftWatch does not build a complete map from project tools. Always check a finding against its linked evidence.

## How it works

The website is built with React, TypeScript and Vite. The API—the part that saves and retrieves data—uses FastAPI and SQLAlchemy. Local development uses SQLite; the Docker Compose setup uses PostgreSQL. DriftWatch saves teams, projects, evidence, dependencies, decisions, findings, review history and in-app notifications.

The API hashes passwords, protects sign-in sessions, checks changes, keeps each organisation's data separate and ends sessions when people sign out. These are useful starting protections, but they do not mean the app is ready for production. The remaining security and operations work is listed in [SECURITY.md](https://github.com/ujjavala/drift-watch/blob/main/SECURITY.md).

The scanner does not understand every connection between teams, build a full dependency map or make AI-based decisions. It checks the evidence and decisions people have added, including public Jira issues loaded into the demo or imported by an admin. The Jira sample stores an issue's key, summary, status and timestamps; it does not read comments or attachments. Loading the sample is a manual action, not an automatic sync. DriftWatch does not read private Jira, Slack, Teams, GitHub or other services, scan PDF or Word files, analyse audio or images, or send email and push messages. Scheduled checks repeat the same rules over saved information; they do not fetch new source data.

## MCP and OpenClaw

The problem DriftWatch tackles—people working from separate pieces of information—is also why an agent can help. OpenClaw is at the heart of DriftWatch's agent workflow: it gives an AI assistant a way to use DriftWatch's tools and follow five included skills. The read-only `driftwatch-radar` skill combines current findings, recent audit events, monitoring status, assignments and dismissal patterns into a weekly briefing, with links to source evidence. The `driftwatch-diagram-review` skill can inspect an image attached to the conversation and compare visible labels with saved text evidence when a vision-capable model is configured. That image is not stored in DriftWatch, and the skill cannot create or alter findings. After a visitor loads the public Kafka sample in Northstar or an admin imports public Jira issues, OpenClaw can search them with the existing evidence-search tool and receive the original Jira link. The local MCP connection can also search findings, open a finding's source material, run a scan, check the monitoring schedule, run a monitoring cycle, list team assignments, review categorized dismissal feedback, and list recent finding events. The feedback and event tools are read-only; unchanged dismissed signals stay suppressed, changed candidates reopen, and people—not OpenClaw—decide whether scan rules should change. OpenClaw does not import Jira. The tools are limited to the organisation ID configured for that local process.

OpenClaw helps people ask questions and take the next step without manually searching every screen. It does not replace DriftWatch or decide whether a warning is true. DriftWatch's rules still create the findings, and people still review them. OpenClaw is optional: the website and API work without it.

Admins can also schedule checks and send matching findings to team contacts as in-app assignments. DriftWatch records the assignment and review history, but does not send email, chat messages or webhooks. A team contact is a label, not proof that the person has a DriftWatch account.

Application tests used disposable SQLite and PostgreSQL databases with made-up organisation data. In Docker, an admin imported three live issue summaries from Apache Kafka's public Jira project, and a fresh Northstar demo loaded five more. The records appeared in DriftWatch with links to their public Jira pages; resetting the demo removed its five Jira records and kept the Northstar sample. The requests used no Jira credentials and did not write to Jira. The checks that passed were:

- **Backend:** the fifteen-test workflow suite passed locally, including categorized dismissal reasons, split identity/evidence-state suppression, presentation-only and confidence-jitter stability, material-evidence reopening, prior-reason retention in notifications, and the tenant-scoped recent-events tool.
- **Frontend:** the TypeScript check, production build and eight Vitest tests passed locally on Node.js 24.24.0. The tests cover the Evidence Library, Chrome on-device feedback assistance and reopened-notification display. The screenshot workflow also exercised the demo loader in a real browser; there is no automated browser end-to-end suite yet.
- **Database migrations:** a disposable SQLite database upgraded through `0005_split_finding_fingerprints`; a simulated `0004_dismissal_feedback` schema verified that the new migration adds the identity and evidence-state columns.
- **Docker Compose:** the backend and web images built, and the PostgreSQL, backend, monitoring worker and web services started in an isolated Compose project. The database became healthy, the API and web-to-API health checks passed, the frontend served its app shell, and PostgreSQL reached migration `0003_monitoring`.
- **MCP tools:** a prior Python test client called the original seven tools. The current workflow regression confirms ten tools are registered and directly tests dismissal feedback and recent finding events, including tenant isolation. The expanded inventory has not yet been re-probed over stdio.
- **OpenClaw:** an isolated profile configured to use this repository as its workspace discovered all five skills. The Gateway health check passed, but no model was configured, so the radar skill's model-driven summary and the vision-based diagram review have not been tested end-to-end.
- **Copilot CLI:** a real read-only call to the monitoring-status tool returned `enabled: false` and an interval of 60 minutes.
- **Claude Code:** it connected to the MCP server, but there were not enough account credits to test an agent call.

More setup detail is in [OPENCLAW_SETUP.md](OPENCLAW_SETUP.md), [MCP_SETUP.md](MCP_SETUP.md) and [TESTING.md](TESTING.md).

## Demo

**Video walkthrough:** [Watch the DriftWatch demo](https://www.youtube.com/watch?v=CsNRaKPOxKM&t=1s).

The fictional Northstar sample data lets you try the workflow:

1. Open the local app; the Northstar sample workspace and its first scan are ready without signing in. The backend creates a separate demo workspace for the visit.
2. Follow the dashboard quick tour, then open the Evidence Library and choose **Load public Jira demo**. DriftWatch adds five current Apache Kafka issues beside the Northstar sample evidence, with links to the original public Jira pages.
3. Acknowledge, investigate, assign, resolve or dismiss a finding, then inspect the audit log.
4. Open **Decisions** to review accepted choices and the conflict signal; review in-app notifications.
5. Create a team or initiative, upload a small TXT or Markdown file, and scan again.

The demo shows possible differences in technical choices, a dependency marked at risk, conflicting decisions, possible duplicate work, changing plans and a possible missing security approval. It can also show real issue metadata from Apache's public Kafka Jira project. This is an optional sample, not a private Jira connection; the no-login workspace does **not** discover every dependency automatically or send email or push messages.

## Track

**Workshop Wonders** — DriftWatch addresses workplace knowledge management and business intelligence: teams can use OpenClaw's tenant-scoped MCP tools and skills to search evidence, inspect findings, run scans and monitoring, and review assignments and dismissal feedback. It turns scattered project information into reviewable coordination signals while leaving decisions with people. This is a workplace workflow, rather than personal administration or a novelty-first autonomous-agent experiment.

## Setup

Source code: [ujjavala/drift-watch on GitHub](https://github.com/ujjavala/drift-watch).

You need Python 3.13 and Node.js 20 or newer to run the app. The current Vitest test dependencies require Node.js 22.19 or newer. Start the API and website in two separate terminals.

### 1. Start the API

```sh
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
DRIFTWATCH_DB=./data/driftwatch-local.db uvicorn main:app --reload --host 127.0.0.1 --port 8000
```

The API creates its local SQLite tables when it starts. You can view the API docs at `http://127.0.0.1:8000/docs`.

### 2. Start the web app

In another terminal, from the repository root:

```sh
npm install
npm run dev -- --host 127.0.0.1
```

Open `http://127.0.0.1:5173` and follow the tour in the sample workspace. To create your own organisation, choose **Create one** on the welcome screen. The website sends API requests to the local server on port 8000.

After creating and signing into an admin account, open the Evidence Library to import five issues from a public Apache Jira project such as `KAFKA`. The import needs an internet connection and saves only public issue keys, summaries, statuses and timestamps. It does not access private Jira projects or change Jira data.

### 3. Run checks

From the repository root:

```sh
cd backend && .venv/bin/python -m pytest -q
cd ..
npm run build
```

The backend tests check common user and data workflows. The build checks the frontend types and creates the production files. To check the database migrations on a new temporary database, run this from the repository root:

```sh
(
	set -e
	cd backend
	migration_db="/tmp/driftwatch-migration-$$.db"
	trap 'rm -f "$migration_db" "$migration_db-wal" "$migration_db-shm"' EXIT
	DATABASE_URL="sqlite:///$migration_db" .venv/bin/alembic upgrade head
)
```

To check that the Compose file is valid without starting containers, run:

```sh
JWT_SECRET=local-check-only docker compose --env-file .env.example config --quiet
```

Docker Compose can also run the app with PostgreSQL; an isolated Compose stack was used to validate the current build and demo Jira flow. Replace the example settings before using Compose. Keep local development private and do not use it with sensitive data.

**Optional OpenClaw check:** first visit the website once so it creates the local sample workspace. From the repository root, list the local organisations and choose one you are allowed to access:

```sh
sqlite3 backend/data/driftwatch-local.db 'SELECT id, name FROM organizations;'
```

Then add the local MCP server to OpenClaw. Use the same database file as the API and replace the organization placeholder with the ID you selected:

```sh
openclaw mcp add driftwatch \
	--command "$PWD/backend/.venv/bin/python" \
	--arg mcp_server.py \
	--cwd "$PWD/backend" \
	--env "DRIFTWATCH_DB=$PWD/backend/data/driftwatch-local.db" \
	--env "DRIFTWATCH_MCP_ORGANIZATION_ID=<your-organisation-id>"
openclaw mcp doctor driftwatch --probe
openclaw mcp probe driftwatch
openclaw skills list
```

These commands check that OpenClaw can start the server, see its tools and find the skills. To ask an OpenClaw agent to use the tools, you also need a local Gateway with an AI model configured; then start a new session and try `/driftwatch-monitor` or `/driftwatch-routing`. Use sample data: a monitoring cycle can save findings and assignments in the database. The MCP server has no client sign-in, so only connect it to a trusted local client.

For OpenClaw to search Jira items, load the public Kafka sample in the Northstar demo or import a public Apache project as an admin. The MCP server reads the same database and returns each issue's source link; it does not import Jira itself.

## What I learned

A demo is more useful when it clearly shows what works and what does not. DriftWatch has a real path from adding evidence, to checking it, to reviewing a finding and recording what a person did. Its saved schedule, run history and in-app assignments extend that path. The public Jira example adds one small external source to the same evidence library, without pretending that private tools or automatic sync are available.

Next, the project needs broader, permission-aware connections to planning and communication tools, automatic source updates, a successful OpenClaw agent test with a configured model, and more work before it is ready to run in production. DriftWatch is a working starting point, not a finished product.

**Built with:** Python, FastAPI, SQLAlchemy, SQLite for local development, PostgreSQL in Docker Compose, React, TypeScript, Vite and the Python MCP SDK.

**Sample data:** Fictional Northstar Digital content. No real organisational data is required for the demo.