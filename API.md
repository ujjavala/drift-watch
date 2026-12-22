# REST API

Base path: `/api`. Interactive schema: `/docs`.

## Authentication and tenant

- `POST /auth/register`, `POST /auth/login`, `POST /auth/logout`, `GET /auth/me`
- Session and CSRF cookies are used by the browser client. Mutating authenticated requests require the matching `X-CSRF-Token` header.
- Authenticated data routes scope reads and writes to the user's organization.

## Product workflows

- `GET /health`, `GET /summary`
- `GET /teams`, `POST /teams`
- `GET /initiatives`, `POST /initiatives`, `PATCH /initiatives/{id}`
- `GET /dependencies`, `POST /dependencies`, `PATCH /dependencies/{id}`, `DELETE /dependencies/{id}`
- `GET /decisions`, `POST /decisions`, `PATCH /decisions/{id}`, `DELETE /decisions/{id}`
- `GET /findings?status=New`, `GET /findings/{id}` (includes linked evidence)
- `POST /findings/{id}/actions` with `acknowledge`, `investigate`, `resolve`, `dismiss`, or `assign` (owner required). Finding dismissal requires a non-empty reason (maximum 1,000 characters); `feedback_category` accepts `false_positive`, `stale_evidence`, `duplicate`, `expected_behavior`, `evidence_quality`, or `other` (defaults to `other` for older clients).
- `GET /evidence`, `POST /evidence/upload` (TXT/Markdown, max 5 MB; optional multipart fields: `team`, `initiative_id`, `author`, `source_url`)
- `POST /integrations/jira/sync` (workspace admin only; imports up to 20 public Apache Jira issues by project key, default `KAFKA`)
- `POST /demo/jira/load` (demo-role only and disabled in production; loads five issues from the fixed public Apache Kafka project into the current demo organization)
- `POST /scan`
- `GET /audit` returns structured dismissal `reason`, `feedback_category`, and `finding_fingerprint` fields in addition to the action and actor.
- `GET /notifications`, `POST /notifications/{id}/actions` with `acknowledge` or `dismiss` (reason required)
- `POST /demo/start` (local-development only; creates an isolated sample workspace and session without credentials)
- `POST /demo/load`, `POST /demo/reset` (reset removes demo-owned records, preserves customer-owned records, then reloads the seed)
- `POST /ai/feedback-classify` suggests a dismissal category from a reason and finding context using deterministic backend fallback rules. It is authenticated and tenant-scoped; the browser calls it only after Chrome on-device assistance is unavailable or fails. Suggestions do not dismiss findings or change rules.

Each scan stores a stable identity from finding type and affected teams/initiatives, plus an evidence-state hash over linked evidence IDs/content, relevant evidence metadata, impact/actions, and the rule version. A finding-title/description rewrite or severity/confidence jitter alone does not reopen a dismissal; a material evidence-state change reopens once, and the unread notification includes the previous dismissal category and reason. Legacy dismissed findings are baselined on their first scan after migration to avoid spurious reopens.

Both Jira endpoints make anonymous, read-only requests to Apache's public Jira instance and store only issue keys, summaries, statuses and timestamps as tenant-scoped evidence with source links. The demo endpoint is fixed to five Kafka issues, only accepts the demo role, and is unavailable in production. Neither endpoint reads comments or attachments, accepts credentials, or writes back to Jira. Admin imports are manual and limited to the requested page (maximum 20 issues). The scanner is deterministic and heuristic-based; it does not call an external AI service. It can report selected overlap, capability-reuse, commitment-drift, architecture-divergence, dependency-risk, decision-conflict and security-governance signals. Dependencies are manually maintained rather than inferred from connectors. Private Jira, other providers and unsupported formats are not simulated as connected. Uploads are text-only; production malware scanning, extraction and retention controls remain outstanding. Run locally and consult [SECURITY.md](SECURITY.md) before deployment.
