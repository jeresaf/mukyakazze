# Phase 05B.3 — Administration security qualification, first gate

Baseline: `a55547978b88f622db726df72e0607cf5277c964` (108 backend and five browser cases passed on GitHub).

Changes:
- Admin API responses (including errors and logout) are explicitly non-cacheable at the Django response boundary. The existing private media policy is retained. This cannot erase copies already held by clients or enforce behavior of noncompliant intermediaries.
- Nginx serves a Content Security Policy restricting scripts and network requests to the application origin, blocking plugins and framing. Dynamic inline styles and data/blob images remain allowed for the existing interface. This is not an XSS-proof guarantee.
- Non-debug Django startup rejects an empty or unrestricted `*` host allowlist. Existing development settings remain usable.
- Backend tests cover anonymous route access, role-specific reads, CSRF and logout, PostgreSQL append-only audit/verification triggers, host policy, and existing login throttling behavior. A browser test checks the actual served response headers.

Expected qualification: 124 backend and six browser cases, React build, migration consistency. No new schema migration. Hosted CI executes both suites on pushes. These counts are targets, not execution evidence.

Open release gates: full write/object/role matrix, proxy-aware rate limiting (the current remote address may be the reverse proxy; do not trust client-supplied forwarded headers), bounded throttle-bucket retention, dependency lock and vulnerability audit, deployment-specific HTTPS/proxy configuration and least-privilege database roles, hostile media/workbook cases, real persisted multi-user browser workflows, load testing, backup/restore, accessibility and production acceptance. Existing append-only triggers do not protect against a privileged database owner who can disable them. No public deployment is authorized by this gate.
