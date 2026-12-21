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
- `POST /findings/{id}/actions` with `acknowledge`, `investigate`, `resolve`, `dismiss` (reason required), or `assign` (owner required)
- `GET /evidence`, `POST /evidence/upload` (TXT/Markdown, max 5 MB; optional multipart fields: `team`, `initiative_id`, `author`, `source_url`)
- `POST /scan`
- `GET /audit`
- `GET /notifications`, `POST /notifications/{id}/actions` with `acknowledge` or `dismiss` (reason required)
- `POST /demo/start` (local-development only; creates an isolated sample workspace and session without credentials)
- `POST /demo/load`, `POST /demo/reset` (reset removes demo-owned records, preserves customer-owned records, then reloads the seed)

The scanner is deterministic and heuristic-based; it does not call an external AI service. It can report selected overlap, capability-reuse, commitment-drift, architecture-divergence, dependency-risk, decision-conflict and security-governance signals. Dependencies are manually maintained rather than inferred from connectors. Unsupported formats and integrations are not simulated as connected. Uploads are text-only; production malware scanning, extraction and retention controls remain outstanding. Run locally and consult [SECURITY.md](SECURITY.md) before deployment.
