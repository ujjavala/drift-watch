# Integrations

## Available: public Apache Jira sample

A signed-in workspace admin can use the Evidence Library to import five issues per request from the public Apache Jira instance. The REST endpoint accepts a project key and up to 20 issues per request. The importer asks only for the issue key, summary, status, created time and updated time. It does not read comments or attachments, needs no Jira credentials, and never writes to Jira.

The no-login Northstar demo also has a **Load public Jira demo** button. It fetches five current issues from the fixed Apache Kafka project and saves them as demo evidence beside the fictional Northstar records. Demo reset removes those Jira records. This demo route is available only outside production and only to a demo workspace.

Each issue is stored as tenant-scoped evidence with a link to the public Jira page. Repeating an import updates changed records instead of creating duplicates. These are manual, bounded sample imports—not a full connector, automatic sync, or backfill. The admin web form accepts a public Apache project key; the demo always uses Kafka (`KAFKA`).

After either path, the local MCP server can search the same evidence and return its source link to OpenClaw. Jira loading is available through the web app: the sample route is fixed to five Kafka issues in a local demo workspace, while the configurable public-project import requires an authenticated admin. MCP does not have an import tool. The MCP server is a trusted local process with no client sign-in, so only connect it to a trusted local client.

## Not implemented

There is no connector for private Jira sites or projects, Confluence, Slack, Teams, GitHub, Telegram or email. There are no webhooks, background source syncs, comment/attachment ingestion, or outbound messages. Do not enter third-party credentials or describe these services as connected.
