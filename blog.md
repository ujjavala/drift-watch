*This is a submission for the [OpenClaw Challenge: Round 2](https://dev.to/challenges/openclaw-2026-12-16).* 

# DriftWatch: Giving AI Agents an Organisational Radar

A team is building a notification service. Another team may be building something similar. A third team depends on an API that could be late.

Each team may be doing good work. The risk is that nobody can see how all the plans fit together. Teams may repeat work, miss a dependency, or discover a delay too late.

**DriftWatch** is a way to make those connections easier to see. It brings written evidence from across teams into one place, points out possible risks, and shows the evidence behind each one. The goal is to help people spot and discuss problems in time, while keeping them in control of decisions.

## What it does

DriftWatch brings together text evidence, decisions and dependencies from team workflows, then highlights possible repeated work, changing plans, risky dependencies, conflicting decisions and approval gaps.

People can upload text or Markdown files, add teams and projects, and record dependencies and decisions. The Northstar demo can load five public Apache Kafka Jira issues, and a signed-in admin can import five issues at a time from another public Apache Jira project. Imports use anonymous, read-only access. DriftWatch's visible scanning rules evaluate submitted text and saved workspace information. The OpenClaw diagram-review skill guides a vision-capable assistant through comparing an image attached in chat with saved text evidence and returning its review in the conversation.

DriftWatch can flag:

1. **Work that may overlap** — two teams have written about similar work.
2. **A plan that may have changed** — dates or delivery statements do not appear to match.
3. **A possible missing security approval** — a document mentions sensitive data but no approval was found.
4. **Different technical choices** — related documents describe different ways to handle sign-in.
5. **A risky dependency** — a recorded dependency is marked at risk, blocked, or past its target date.
6. **Conflicting decisions** — two different choices are marked as accepted for the same topic.
7. **Something another team may be able to reuse** — similar work includes clear language about reuse.

Each finding links to its source information so people can review the evidence and decide what to do. The rules are simple and visible, making the reasoning easy to follow and the demo repeatable.

## A working local application

Open DriftWatch locally to explore the Northstar sample workspace and guided tour. Create an account to work in a separate workspace of your own, add teams and projects, upload evidence, run scans and review findings. Sample data follows the same storage and API path while remaining isolated in its workspace.

The implemented screens cover:

- Create an account, sign in and sign out.
- View a workspace summary, load sample records, upload files and run a scan.
- Search and filter findings, then open a finding to see more detail.
- View possible overlap, changing plans, engineering issues and security concerns.
- Add teams and projects, and update project owners and status.
- Upload TXT and Markdown files with details about the team, project, author and source.
- Let visitors add five public Kafka Jira issues to the Northstar demo, or let an admin import five issues from another public Apache Jira project. Each record keeps its issue link so people and OpenClaw can check the original.
- Record dependencies and decisions, then update or remove them.
- Review an audit log and acknowledge, investigate, resolve or assign findings. Dismissals capture a category and reason; Chrome on-device AI can suggest a category, with backend suggestions available as a fallback. Unchanged signals stay suppressed, while materially changed candidates reopen.
- Review in-app notifications and record why one was dismissed.
- Configure a stakeholder name or contact label for each team. Monitoring records matching open finding/contact pairs as routed assignments with audit events; if exactly one contact matches and the finding has no owner, that contact label is saved as its owner.
- Use the included `driftwatch-radar` skill to guide a read-only weekly briefing of recent finding changes, monitoring status, routed assignments and dismissal trends.
- Use the included `driftwatch-diagram-review` skill to guide a vision-capable assistant through a read-only comparison of a chat-attached architecture diagram with saved text evidence; the review is returned in the conversation.

### Screens from the local sample workspace

These screenshots come from the running app and show fictional Northstar records alongside a bounded sample of public Apache Kafka issues.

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

Record known dependencies in the register to give DriftWatch context for dependency-risk signals. Each finding links to its source evidence for review.

## How it works

The website is built with React, TypeScript and Vite. The API—the part that saves and retrieves data—uses FastAPI and SQLAlchemy. Local development uses SQLite; the Docker Compose setup uses PostgreSQL. DriftWatch saves teams, projects, evidence, dependencies, decisions, findings, review history and in-app notifications.

The API hashes passwords, protects sign-in sessions, checks changes, keeps each organisation's data separate and ends sessions when people sign out. Security configuration and deployment guidance are documented in [SECURITY.md](https://github.com/ujjavala/drift-watch/blob/main/SECURITY.md).

The scanner applies visible rules to uploaded TXT and Markdown evidence, recorded decisions and dependencies, as well as public Jira metadata added to the workspace. Jira records include the issue key, summary, status and timestamps. Admins can add public Jira issues to enrich a workspace, and scheduled checks apply the same rules to saved workspace information.

## MCP and OpenClaw

The problem DriftWatch tackles—people working from separate pieces of information—is also why an agent can help. The local MCP server exposes ten tools scoped to the configured organisation, and the repository includes five OpenClaw workflow skills. The read-only `driftwatch-radar` skill directs a weekly briefing that combines current findings, recent audit events, monitoring status, unread routed assignments and dismissal patterns, with links to source evidence. The `driftwatch-diagram-review` skill guides a vision-capable assistant to compare visible labels in a chat-attached image with saved text evidence and return a review in the conversation. Its workflow leaves saved findings unchanged. The evidence-search tool returns imported public Jira records with their original issue links. Other MCP tools search findings, open source material, run scans and monitoring cycles, check schedules, and list assignments, dismissal feedback and recent finding events. Feedback and event tools are read-only; unchanged dismissed signals stay suppressed, changed candidates reopen, and people retain control over rule changes.

With the local MCP server configured in OpenClaw, an assistant can use these tools to search, inspect and act on DriftWatch information. DriftWatch's rules generate findings, while source links and audit history support human review. The integration complements the website and API, which can also be used directly.

Admins can schedule checks and configure stakeholder routes by team. Monitoring records each newly matched finding/contact pair as a routed assignment with an audit event; when exactly one contact matches and the finding has no owner, that contact label becomes the owner.

Validation uses synthetic organizations and disposable databases. The backend workflow suite passes 15 tests, including tenant-scoped recent finding events and dismissal re-raise behavior. The frontend TypeScript check, production build and eight Vitest tests pass on Node.js 24.24.0. SQLite migrations upgrade through `0005_split_finding_fingerprints`, including an upgrade check from a `0004_dismissal_feedback` schema. Workflow tests verify that ten MCP tools are registered and exercise feedback and recent-event functions with tenant isolation. OpenClaw discovers all five skills when the repository is configured as its workspace. Public Jira imports use anonymous read-only requests and preserve links to Apache's public issue pages.

More setup detail is in [OPENCLAW_SETUP.md](https://github.com/ujjavala/drift-watch/blob/main/OPENCLAW_SETUP.md), [MCP_SETUP.md](https://github.com/ujjavala/drift-watch/blob/main/MCP_SETUP.md) and [TESTING.md](https://github.com/ujjavala/drift-watch/blob/main/TESTING.md).

## Demo

**Video walkthrough:** [Watch the DriftWatch demo](https://www.youtube.com/watch?v=CsNRaKPOxKM&t=1s).

The fictional Northstar sample data lets you try the workflow:

1. Open the local app; the Northstar sample workspace and its first scan are ready without signing in. The backend creates a separate demo workspace for the visit.
2. Follow the dashboard quick tour, then open the Evidence Library and choose **Load public Jira demo**. DriftWatch adds five current Apache Kafka issues beside the Northstar sample evidence, with links to the original public Jira pages.
3. Acknowledge, investigate, assign, resolve or dismiss a finding, then inspect the audit log.
4. Open **Decisions** to review accepted choices and the conflict signal; review in-app notifications.
5. Create a team or initiative, upload a small TXT or Markdown file, and scan again.

The demo shows possible differences in technical choices, a dependency marked at risk, conflicting decisions, possible duplicate work, changing plans and a possible missing security approval. It also brings public Apache Kafka issue metadata into the fictional Northstar workspace, with source links available for review.

## Track

**Workshop Wonders** — DriftWatch addresses workplace knowledge management and business intelligence: teams can use OpenClaw's tenant-scoped MCP tools and skills to search evidence, inspect findings, run scans and monitoring, and review assignments and dismissal feedback. It turns scattered project information into reviewable coordination signals while leaving decisions with people.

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

After creating and signing into an admin account, open the Evidence Library to import five issues from a public Apache Jira project such as `KAFKA`. The import uses an internet connection to add public issue keys, summaries, statuses and timestamps through read-only access.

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

Docker Compose runs the app with PostgreSQL. Replace the example settings before using Compose, and keep local development private with sample data.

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

These commands check that OpenClaw can start the server, see its tools and find the skills. To ask an OpenClaw agent to use the tools, configure a local Gateway with an AI model, start a new session and try `/driftwatch-monitor` or `/driftwatch-routing`. Use sample data: a monitoring cycle can save findings and assignments in the database. Connect the local MCP server to trusted OpenClaw clients; the configured organisation ID scopes its data access.

For OpenClaw to search Jira items, load the public Kafka sample in the Northstar demo or import a public Apache project as an admin. OpenClaw searches the saved issue records and returns each issue's source link.

## What I learned

A strong demo connects evidence to action: add source material, run checks, inspect a finding and record a person's decision. Monitoring schedules, run history and routed-assignment records make follow-up auditable. The public Jira example adds external context to the same evidence library through a bounded, anonymous, read-only import.

The OpenClaw integration pairs tenant-scoped MCP tools with workflow skills. The radar skill guides an evidence-linked summary of finding events, monitoring status, routed assignments and dismissal trends; the diagram-review skill guides a read-only comparison of an attached architecture image with saved text evidence. Source links help people inspect the evidence, and both skills leave decisions with people.

DriftWatch brings these principles together in a practical team workflow: visible signals, linked evidence, auditable follow-up and AI assistance that supports accountable human decisions.

**Built with:** Python, FastAPI, SQLAlchemy, SQLite for local development, PostgreSQL in Docker Compose, React, TypeScript, Vite and the Python MCP SDK.

**Sample data:** Fictional Northstar Digital content. No real organisational data is required for the demo.