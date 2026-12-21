# Security status

## Implemented controls

- Argon2id password hashing through `pwdlib`.
- Signed, HTTP-only, SameSite session cookies with 12-hour expiry, server-side session records and immediate logout revocation.
- Double-submit CSRF validation for mutating authenticated requests.
- Organization scoping for customer data routes and notification/finding actions.
- Evidence uploads limited to UTF-8 text/Markdown and 5 MB; duplicate content hashes are detected.
- Production mode refuses to start without `JWT_SECRET` and enables secure cookies.

## Not production-ready

Before handling sensitive data or public deployment, implement and independently review: login/register rate limits and abuse detection; password reset, email verification, invitations and MFA; authorization roles beyond the current organization-level access; secrets rotation and key management; strict upload MIME/content validation, malware scanning and retention/deletion policy; reviewed immutable Alembic migrations and backup/restore drills; HTTPS/reverse-proxy and secure headers; audit coverage/retention; operational monitoring and incident response; and a security test suite including dependency and penetration testing.

The local MCP server is a trusted-process integration, not an externally authenticated service. Do not expose it to untrusted agents. No email/push notification transport is implemented; notifications are in-app only. Do not use production or sensitive data until the blockers above are addressed.
