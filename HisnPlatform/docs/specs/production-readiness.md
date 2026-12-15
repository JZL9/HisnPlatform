# Production readiness — HISN 2.0 Phase 0 and 0.5

Working checklist for making Phase 0 (staff console, AI gateway, gating, flags) and Phase 0.5
(landing, sign-up, routing, shells) safe to deploy. Each item names its evidence when done.

| # | Item | Status | Evidence |
| --- | --- | --- | --- |
| 1 | `manage.py check --deploy` clean with production settings | done | New checks `hisn.W001` (per-process cache), `hisn.E001` (cache table missing), `hisn.W002` (no encryption key) in `core/checks.py`, tested in `core/test_deploy_checks.py`. With production settings only `security.W004` remains: HSTS is set by the operator through `DJANGO_HSTS_SECONDS` once HTTPS is confirmed. |
| 2 | Rate limits (sign-up, 2FA) shared across gunicorn workers | done | `HISN_CACHE=database` is the production default (`config/settings.py`); client IP resolved like django-axes. |
| 3 | Security review of the Phase 0 and 0.5 code, findings fixed | done | Fixed: staff 2FA attempt counter was read-then-write (parallel guesses could exceed 5), now atomic (`accounts.ratelimit.hit_key`). Checked: `next` handling on sign-in and 2FA, mass assignment on public forms, CSRF, session rotation on sign-in, unsafe template output. Accepted risks below. |
| 4 | Overview redesign: one score and "your next 3 actions" (phase-0.5 §4.5) | done | `core/views.py` `_workspace_score`, `_next_actions`; earlier cards and lists under "Details"; `core/test_overview.py`. Arabic added; `core/test_i18n.py` now also checks placeholders the way `msgfmt --check-format` does, so the Docker `compilemessages` step does not fail. |
| 5 | Staff and consultant screens checked in the browser | done | Rendered from the preview database and shown with the live CSS: consultant home, staff dashboard, queue, admin and style guide at 1280 px light; consultant home and queue at 360 px dark, no horizontal scroll. Fixed: staff group codes shown instead of names (admin page, invitation page); dates in staff tables broke apart in RTL. |
| 6 | Container start-up runs every required step (migrate, cache table) | done | `Dockerfile` CMD runs `migrate`, `createcachetable`, `check --deploy --fail-level ERROR`, then gunicorn; compose `web` runs `createcachetable`. |
| 7 | Full suite green, docs and readiness updated | done | 256 tests OK, `check` clean, `makemigrations --check` clean (December 2026). `docs/readiness.md` updated. |
| 8 | Health check for load balancers and Docker | done | `GET /healthz/` checks the database, sets no cookies, returns 503 when the database is down, and is exempt from the HTTPS redirect. Dockerfile `HEALTHCHECK`. `core/test_healthz.py`. |
| 9 | Content Security Policy | done | Django 6 `SECURE_CSP`: self plus the pinned jsDelivr files, forms to self and Moyasar checkout, no inline script or style, `frame-ancestors 'none'`. Style guide inline styles moved to CSS; htmx inline indicator styles turned off. Browser check: landing, overview, findings, billing and pricing load with no CSP errors. `HISN_CSP_REPORT_ONLY=1` switches to report-only. `core/test_csp.py` also scans templates for inline code. |
| 10 | Production logging and gunicorn | done | One line per event with time, level and source; `django.security` warnings kept, 4xx request noise dropped. Gunicorn: `WEB_CONCURRENCY`, `GUNICORN_TIMEOUT`, worker recycling after 1000 requests, access and error logs to stdout. |
| 11 | Landing page weight | measured | 341 KB over 15 requests, all loaded by 121 ms locally, layout shift 0, one `h1`, no images without `alt`. Paint timing and the Lighthouse score need a person with the page on screen (a hidden pane does not paint). |
| 12 | Branded error pages | done | `templates/404.html`, `403.html`, `403_csrf.html` (expired form), `400.html`, and a self-contained bilingual `500.html` that needs no request, user or database. Arabic added. `core/test_public_files.py`. |
| 13 | robots.txt and security.txt | done | `/robots.txt` keeps `/app/`, `/accounts/`, `/staff/`, `/consultant/` and `/demo/` out of search engines. `/.well-known/security.txt` (RFC 9116, Expires rolls 180 days ahead) once `HISN_SECURITY_CONTACT` is set. |
| 14 | Operator mistakes caught at start | done | New deploy checks: `hisn.W003` console email, `hisn.W004` admin at `/admin/`, `hisn.W005` no security contact. With production settings and nothing filled in, `check --deploy` lists exactly W002–W005 and the HSTS warning. Postgres connections are health-checked before reuse (`CONN_HEALTH_CHECKS`). |
| 15 | Deployment runbook | done | `docs/deploy.md`: processes, settings, first start, releases, backups and restore, and a table of failures with what to do. Commands checked against the code. |
| 16 | Run as a container on PostgreSQL | done | Full suite on PostgreSQL 17 in the image (271 OK). Image run with production settings: public pages, sign-up, real verification email through Mailpit, domain add, overview; `create_platform_admin`, staff invitation, two-factor setup with the encrypted key, team page and audit log; worker started, ran a job and stopped cleanly; no errors in the logs. `msgfmt --check-format`: 1135 Arabic messages OK. |
| 17 | Fixed: every page failed in the production image | done | The image ran `collectstatic` without `HISN_ENV=production`, so no manifest was built and every page (including the error page) raised "Missing staticfiles manifest entry". Dockerfile now builds with `HISN_ENV=production`. Present before this work. |
| 18 | Fixed: container health check failed with a real domain | done | The Docker health check called 127.0.0.1, which production `ALLOWED_HOSTS` rejects. `config/healthcheck.py` sends the first allowed host; checked healthy with only `hisn.example.com` allowed. `config/test_healthcheck.py`. |
| 19 | CI builds and smoke-tests the image | done | New `image` job in `.github/workflows/ci.yml`: builds, starts with Postgres and production settings, waits for healthy, loads six pages and checks the static files are hashed. Its commands were run locally; it has not run on GitHub yet. |

Needs people, not code: Lighthouse scores for `/`, native Arabic copy review, SMTP for invitation
email, `CREDENTIALS_ENCRYPTION_KEY` in production, first Platform Admin via `create_platform_admin`.

## Accepted risks (security review, December 2026)

- **Account enumeration on sign-up.** The company and consultant forms say when an email already has an account. This is the usual trade-off for a sign-up form; sign-in does not reveal it.
- **Lockout per identifier.** django-axes counts failures per submitted identifier and address, so one person can try both the email and the username of an older account. New accounts have the email as their username, so this only affects accounts created before Phase 0.5.
- **Invitation link in server logs.** The staff invitation token is in the URL. It works once and expires in 72 hours; only its hash is stored.
- **First 2FA enrolment.** Someone who has an invited staff member's new password before that person enrols could enrol their own phone. The invitation flow goes straight from setting the password to enrolment, which keeps this window short.
