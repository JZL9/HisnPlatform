# Readiness

## Decision

**No-go for a live pilot with real customers.** The application is complete enough for a classroom demonstration and a closed test using the labeled demo workspace. A live pilot needs the external items below confirmed first.

Status values:

- `live-verified`: proven against the real provider in production.
- `sandbox-verified`: proven against the provider's test environment.
- `fixture-tested`: proven with automated tests and recorded sample data only.
- `blocked`: built, but cannot be proven until a credential or account exists.
- `unfinished`: not built.

## Capabilities

| Capability | Status | Evidence | What unblocks it |
| --- | --- | --- | --- |
| Accounts, email verification, lockout | fixture-tested | `accounts/tests.py` | SMTP provider for real mail |
| Workspaces, roles, invitations, tenant isolation | fixture-tested | `organizations/tests.py` | |
| Domain ownership proof (DNS TXT) | fixture-tested | `domains/tests.py` | A real domain to verify on staging |
| Email, web and DNS checks | fixture-tested | `domains/tests.py`, demo journey | Run against a team-owned domain on staging |
| Network guard (no private or internal targets) | fixture-tested | `NetworkGuardTests` | |
| Score with coverage | fixture-tested | `ScoringTests` | |
| Findings, assignment, recheck, risk exceptions | fixture-tested | `findings/tests.py` | |
| Cloudflare read-only connection | blocked | Rules and flow mocked in `integrations/tests.py`; sample connection works | A zone-scoped read token for a team-owned zone |
| Microsoft 365 read-only connection | blocked | Rules mocked; sample connection works | App registration and admin consent in a test tenant |
| Credential encryption (AES-256-GCM) | fixture-tested | `CryptoTests` | `CREDENTIALS_ENCRYPTION_KEY` set per environment |
| Suspicious message and invoice review | fixture-tested | `reviews/tests.py` | |
| Reports (HTML) | fixture-tested | `reports/tests.py` | |
| Reports (PDF) | fixture-tested | Arabic PDF renders in the Docker image; on Windows without Pango the page offers print instead | |
| In-app notifications and email alerts | fixture-tested | `notifications/tests.py` | SMTP provider |
| Telegram alerts | blocked | Message content tested with a mock | Bot token |
| Moyasar subscriptions and webhooks | blocked | Status mapping, webhook secret, dedupe and environment checks tested with mocks | Merchant activation, test keys, plan IDs, webhook secret |
| Demo billing transitions | fixture-tested | `DemoBillingTests` | |
| DeepSeek explanations | blocked | Budget ceiling, payload, cache, timeout tested with mocks; fallback text always works | Prepaid key with a USD 5 limit |
| Background jobs and scheduler | fixture-tested | `JobTests` | Worker process on the host |
| Arabic translation | fixture-tested | 892 strings, none missing | Native speaker review |
| Responsive layout | unfinished | Built with Bootstrap; not yet checked by hand at 360, 768 and 1440 px | Manual pass by the team |

## External dependencies

| Dependency | Needed for | Status | Owner |
| --- | --- | --- | --- |
| Hosting (Linux VPS or container host) | Live pilot | unconfirmed | A |
| Domain and DNS access | Live pilot, callbacks | unconfirmed | A |
| SMTP provider | Verification, password reset, alerts | unconfirmed | A |
| Microsoft 365 app registration and admin consent | Workflow 2 | unconfirmed | A |
| Cloudflare zone-scoped read token | Workflow 2 | unconfirmed | A |
| Telegram bot | Business alerts | unconfirmed | A |
| Moyasar merchant activation, subscriptions, plan IDs | Paid plans | unconfirmed | B |
| DeepSeek prepaid key | Optional explanations | unconfirmed | B |
| CDN or cloud storage | Large public assets | unconfirmed | B |
| Privacy, billing and tax review | Real data or payments | unconfirmed | Both |

## Rules that stay in force

- Customer infrastructure is read only. HISN never changes settings for a customer.
- Access to paid features starts only after HISN reads the subscription from Moyasar on the server. Redirects and browser status values grant nothing.
- HISN never collects card details; the card form belongs to Moyasar.
- Demo workspaces never run network checks, send external messages, charge money or call DeepSeek.
- Message text and invoices are analyzed in memory and never stored or sent to DeepSeek.

## HISN 2.0 — Phase 0

| Capability | Status | Evidence | What unblocks it |
| --- | --- | --- | --- |
| AI gateway (purposes, schema validation, fallback, tenant-scoped cache, per-workspace budget) | fixture-tested | `core/test_ai_gateway.py`, existing `AIBudgetTests` | DeepSeek key stays `blocked` as above |
| Account types and Django admin limited to superusers | fixture-tested | `accounts/test_account_type.py` | |
| Staff console: groups, levels, invitations, TOTP 2FA, recovery codes, audit, queues, platform settings | fixture-tested | `staff/tests/` | `CREDENTIALS_ENCRYPTION_KEY` set (2FA refuses to enrol without it); SMTP for invitation email |
| Plan gating and feature flags for 2.0 features | fixture-tested | `billing/test_gating.py`, `core/test_flags.py` | Final gating (D8) |
| Arabic strings for the staff console | unfinished | New strings are not yet in `locale/ar` | Translation pass (gettext tools not installed on the dev machine) |

## HISN 2.0 — Phase 0.5

| Capability | Status | Evidence | What unblocks it |
| --- | --- | --- | --- |
| Landing page and pricing (flag `landing_v2`, off by default) | fixture-tested | `core/test_landing.py` | Screenshots and Lighthouse on the preview, native Arabic copy review, then turn the flag on |
| Sign-up chooser, company and consultant sign-up, email sign-in, routing by account type | fixture-tested | `accounts/test_signup_routing.py` | |
| Company and consultant app shells, locked-feature hints, plan badge | fixture-tested | `core/test_shells.py` | Overview redesign (one score and three next actions) still open |
| Self-hosted IBM Plex Sans Arabic (no Google Fonts) | fixture-tested | `core/test_landing.py` | |
| Arabic catalog complete | fixture-tested | `core/test_i18n.py` (works without gettext tools) | Native-speaker copy pass |
| Sign-up rate limit (10 per hour per address) | fixture-tested | `accounts/test_signup_routing.py` | A shared cache (Redis or database) in production; LocMem counts per worker |
| Responsive layout of `/app/` and `/pricing/` (AR, light and dark, 360/768/1440 px) | browser-checked | Built-in browser on the local database after `migrate`, December 2026: no horizontal scroll at 360 px, font self-hosted, compare table opens in place; signed-out pages fetched and checked for labels | |
| Landing page `/` layout (flag on locally) | browser-checked | Built-in browser, December 2026: AR at 1440 light and 360 dark, EN at 768 light; primary button above the fold at 360 px, no horizontal scroll, report-card animation ends on 86 with both items fixed | |
| Lighthouse mobile scores for `/` | unfinished | — | Run Lighthouse (Chrome DevTools) on `/` with `HISN_FLAGS_ON=landing_v2` and record Performance, Accessibility and LCP here |

## HISN 2.0 — production readiness

Checklist with evidence: `docs/specs/production-readiness.md`.

| Capability | Status | Evidence | What unblocks it |
| --- | --- | --- | --- |
| Deploy checks (`check --deploy`) including HISN cache and key checks | fixture-tested | `core/test_deploy_checks.py` | `DJANGO_HSTS_SECONDS` once HTTPS is confirmed |
| Shared cache for rate limits in production (`HISN_CACHE=database`) | fixture-tested | `config/settings.py`, deploy check `hisn.E001` | `createcachetable` (run by the Docker start command) |
| Overview: one score and the next three actions | fixture-tested | `core/test_overview.py` | |
| Staff and consultant screens | browser-checked | 1280 px and 360 px, December 2026 | |
| Arabic placeholders safe for `compilemessages` | fixture-tested | `core/test_i18n.py` | |
| Health check `/healthz/` (database, no cookies, no HTTPS redirect) | fixture-tested | `core/test_healthz.py` | Point the load balancer at it |
| Content Security Policy (no inline code) | fixture-tested, browser-checked | `core/test_csp.py` | Start with `HISN_CSP_REPORT_ONLY=1` for a week if unsure |
| Landing page Lighthouse score | not measured | 341 KB, 15 requests, layout shift 0 | A person runs Lighthouse on the deployed page |
| Branded 400, 403, expired-form, 404 and 500 pages | fixture-tested | `core/test_public_files.py` | |
| robots.txt and security.txt | fixture-tested, served locally | `core/test_public_files.py` | Set `HISN_SECURITY_CONTACT` |
| Deploy checks for email, admin path and security contact | fixture-tested | `core/test_deploy_checks.py` | Fill in the settings in `docs/deploy.md` |
| Deployment runbook | written | `docs/deploy.md` | Test a backup restore once |
| Production image on PostgreSQL (company and staff journeys, email, worker) | container-checked | December 2026, `docs/specs/production-readiness.md` item 16 | |
| CI image smoke test | written, run locally | `.github/workflows/ci.yml` job `image` | First run on GitHub after commit |

## Retention and account safety

| Capability | Status | Evidence | What unblocks it |
| --- | --- | --- | --- |
| Two-step sign-in for company and consultant accounts (authenticator app, 10 recovery codes, email on change, 5 tries per 15 minutes, off for shared demo accounts) | fixture-tested, browser-checked | `accounts/test_two_factor.py`; setup and settings pages checked in Arabic at 1280 px, December 2026 | `CREDENTIALS_ENCRYPTION_KEY` set (the page explains when it is missing); SMTP for the change emails |
| Weekly summary email (Sunday, owners and analysts, opt-out in alert settings, never twice in a week, never from demos) and in-app preview | fixture-tested, browser-checked | `notifications/test_weekly.py`; preview checked on the demo workspace | SMTP provider; worker running the scheduler |
| Getting-started list on the overview (ticks itself off from real state; owners only; can be hidden) | fixture-tested, browser-checked | `core/test_setup_checklist.py`; Arabic, dark, 360 px and 1280 px | |
