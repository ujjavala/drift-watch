*This is a submission for the [OpenClaw Challenge: Round 2](https://dev.to/challenges/openclaw-2026-12-16).* 

# DriftWatch: Giving AI Agents an Organisational Radar

A team is building a notification service. Another team is doing something similar. A third team is depending on an API whose delivery date may have slipped.

Nobody has necessarily done anything wrong. Each team is working from the information available to them. The problem is that nobody has the complete picture.

That is the problem I wanted to explore with **DriftWatch**: an organisational intelligence application that helps people connect evidence across teams and spot selected risks before they become delivery blockers.

## The idea—and what exists today

The larger product vision is to connect information from planning tools, conversations, meeting notes, architecture documents and engineering activity. A fuller system could reason about duplicated capabilities, shifting commitments, dependencies, conflicting decisions and governance gaps.

The current build is a deliberately narrower, working product slice. It accepts manually uploaded text and Markdown evidence, lets a customer create teams, initiatives, dependencies and decisions, and runs deterministic heuristic checks over that content. It does not connect to Jira, Slack, Teams, GitHub or other external sources, and it does not call an LLM.

Today, the deterministic scanner supports these kinds of signal:

1. **Potential cross-team overlap** — token similarity between evidence associated with different teams or initiatives.
2. **Possible commitment drift** — selected delivery and timing phrases that appear inconsistent across evidence.
3. **A security-approval gap** — selected sensitive-data signals without a detected security-approval signal.
4. **Architecture divergence** — selected conflicting authentication approaches in related evidence.
5. **Dependency risk** — a manually recorded dependency marked at risk or blocked, or past its target date.
6. **Decision conflict** — distinct accepted choices recorded for the same scope.
7. **Capability reuse opportunity** — sufficiently similar cross-team evidence with explicit reuse language.

These are prompts for human review, not authoritative conclusions. Each finding links to its source evidence. The checks are intentionally visible and deterministic so the demo can be repeated and their limits understood.

## A usable application, not just seeded demo findings

On first local visit, DriftWatch creates and opens an isolated Northstar sample workspace automatically—there is no login or registration step. The dashboard includes a short quick tour. Visitors can also choose to create a private workspace with an account, add teams and initiatives, upload supported evidence, scan it, review findings and manage the resulting workflow. The no-login sample entry is for local development; production use requires an account. Sample records use the same tenant-owned data and API paths as customer-entered records.

The implemented screens cover:

- Sign-up, sign-in and sign-out.
- An organisation-scoped overview with current counts and actions to load demo records, upload evidence and run a scan.
- An intelligence feed with search, type filtering and a finding detail drawer.
- Filtered views for overlap, commitment drift, engineering and security-governance signals.
- Team and initiative creation, plus initiative owner, team and status editing.
- An evidence library for TXT and Markdown uploads with team, initiative, author and source-URL attribution.
- A dependency register with create, status-update and delete workflows.
- A decision register with initiative/evidence links, status updates and conflict detection.
- A dedicated audit log and finding actions for acknowledge, investigate, resolve, assign and reason-required dismissal.
- In-app notifications that can be acknowledged or dismissed with a reason.

### Screens from the local sample workspace

These screenshots were captured from the running app with fictional Northstar data. They show the implemented local workflow rather than mockups.

**Overview and quick tour**

![DriftWatch overview showing the sample workspace quick tour, findings, organisational pulse and workflow shortcuts](https://raw.githubusercontent.com/ujjavala/drift-watch/main/blog-media/overview.png)

**Evidence-backed finding details**

![Finding detail drawer with confidence, affected teams, related initiatives, recommended next steps and linked source evidence](https://raw.githubusercontent.com/ujjavala/drift-watch/main/blog-media/finding-detail.png)

**Teams and initiatives**

![Teams and initiatives management screen showing the sample organisation, initiative owners, team links and statuses](https://raw.githubusercontent.com/ujjavala/drift-watch/main/blog-media/teams-initiatives.png)

**Evidence library**

![Evidence library showing uploaded sample documents and their source content](https://raw.githubusercontent.com/ujjavala/drift-watch/main/blog-media/evidence-library.png)

**Recorded dependencies**

![Dependency register showing the at-risk Customer Hub dependency on Messaging Foundation](https://raw.githubusercontent.com/ujjavala/drift-watch/main/blog-media/dependencies.png)

**Decision register**

![Decision register showing two accepted Customer Vault authentication decisions with different recorded approaches](https://raw.githubusercontent.com/ujjavala/drift-watch/main/blog-media/decisions.png)

**In-app notifications**

![In-app notifications for the sample findings, including an acknowledged item and available acknowledge or dismiss actions](https://raw.githubusercontent.com/ujjavala/drift-watch/main/blog-media/notifications.png)

**Auditable finding actions**

![Audit log showing the finding acknowledgment recorded for the sample workspace](https://raw.githubusercontent.com/ujjavala/drift-watch/main/blog-media/audit-log.png)

Dependencies are explicitly recorded by users; DriftWatch does not infer a complete dependency graph from external planning tools. Scanner output is heuristic and should be reviewed against its evidence.

## How the current system works

The frontend is React, TypeScript and Vite. The API is FastAPI with SQLAlchemy. Local development defaults to SQLite; the Compose configuration uses PostgreSQL. The backend stores organisations, users, sessions, teams, initiatives, evidence, dependencies, decisions, findings, audit events and in-app notifications.

The API uses Argon2 password hashing, signed session cookies, CSRF checks on mutating requests, organization-scoped data access and server-side session revocation at logout. These are useful foundations, not a claim of production readiness; outstanding security and operational work is documented in [SECURITY.md](https://github.com/ujjavala/drift-watch/blob/main/SECURITY.md).

The scanner is not a complete knowledge graph, inferred dependency engine or AI reasoning system. Dependency records are entered by users; deterministic rules operate over the evidence and decisions currently stored in the application. External connectors, background ingestion, PDF/DOCX extraction, audio/image analysis and email or push delivery are not implemented.

## MCP and OpenClaw

DriftWatch has a local stdio MCP server with tools for searching findings and evidence, retrieving a finding's evidence, and running the same scan logic. It reads the shared database and requires an explicitly configured organization ID to scope queries. The MCP process has no client authentication; it should only be used in a trusted local environment. I have not verified a connection from an OpenClaw, Claude or Copilot client.

OpenClaw orchestration, scheduled monitoring, autonomous stakeholder routing and dedicated OpenClaw skills remain part of the direction I want to explore—not capabilities delivered by this repository today. MCP exposes local tools; it does not by itself provide autonomous monitoring.

## Demo walkthrough

The fictional Northstar sample data exercises the supported workflow:

1. Open the local app; the sample workspace and its first scan are ready without signing in. The backend creates a separate demo workspace for the visit.
2. Follow the dashboard quick tour to inspect a finding, explore dependencies and upload evidence.
3. Acknowledge, investigate, assign, resolve or dismiss a finding, then inspect the audit log.
4. Open **Decisions** to review accepted choices and the conflict signal; review in-app notifications.
5. Create a team or initiative, upload a small TXT or Markdown file, and scan again.

The demo exercises architecture divergence, a recorded at-risk dependency and a decision conflict as well as overlap, commitment-drift and security-approval signals. It does **not** demonstrate external integrations, inferred dependency graphs or automatic email/push notifications.

## Run locally

Requirements: Python 3.13 (the version used for current backend validation) and Node.js 20 or newer. Run the backend and frontend in separate terminals.

### 1. Start the API

```sh
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
DRIFTWATCH_DB=./data/driftwatch-local.db uvicorn main:app --reload --host 127.0.0.1 --port 8000
```

The local development API creates its SQLite schema automatically. The interactive API documentation is at `http://127.0.0.1:8000/docs`.

### 2. Start the web app

In another terminal, from the repository root:

```sh
npm install
npm run dev -- --host 127.0.0.1
```

Open `http://127.0.0.1:5173` to enter the sample workspace directly and follow its quick tour. To use your own organisation instead, choose **Create one** on the welcome screen. Vite proxies `/api` requests to the local API on port 8000.

### 3. Run checks

From the repository root:

```sh
cd backend && .venv/bin/python -m pytest -q
cd ..
npm run build
```

The current backend suite contains seven workflow tests; it is not comprehensive browser or production coverage. Docker Compose is also available for a PostgreSQL-backed local setup, but replace the placeholder values in `.env.example` before using it. Do not expose the development configuration publicly or use it for sensitive data.

## What I learned

A useful demo does not need to pretend every proposed capability exists. Making the supported path real—bring in evidence, run a repeatable scan, inspect why a finding appeared and take an auditable action—creates a better foundation than seeding a screen with static findings.

The next work is to improve intelligence quality, add browser workflows and real source integrations, and build out operational readiness before deployment. OpenClaw orchestration remains a later direction. The goal is still an organisational radar; this version is a broader, usable workflow slice, not the finished product.

**Built with:** Python, FastAPI, SQLAlchemy, SQLite for local development, PostgreSQL in Docker Compose, React, TypeScript, Vite and the Python MCP SDK.

**Sample data:** Fictional Northstar Digital content. No real organisational data is required for the demo.
