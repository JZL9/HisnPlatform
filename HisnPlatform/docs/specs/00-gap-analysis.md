# 00 — Gap analysis: HISN today vs. HISN 2.0 spec

Source of truth: [`docs/master-prompt.md`](../master-prompt.md). This document is Step 0 (section 12, rule 1). No application code was changed to write it.

Surveyed on 2026-12-15 against the working tree on `main` (which has many uncommitted changes from the team; the analysis reflects the working tree, not the last commit).

---

## 1. What exists today (verified in the code)

| Area | What is there | Files | Notes for 2.0 |
| --- | --- | --- | --- |
| Stack | Django 6.1.4, HTMX, Bootstrap 5.3 RTL/LTR, WhiteNoise, django-axes 9.1, psycopg 3, msal, weasyprint, dnspython | `requirements.txt`, `config/settings.py` | No TOTP library, no image/QR library beyond Pillow. CI (`/.github/workflows/ci.yml`, moved to repo root in the working tree) runs Python 3.14 + Postgres 17, `compilemessages`, `check`, `makemigrations --check`, `test`. |
| Users | `accounts.User(AbstractUser)` with unique `email`, `email_verified_at`. Sign-up = `username` + `email` + `password1` + `password2`; login by **username**. After sign-up → `organizations:create` (company name asked on a second page). | `accounts/` | No `account_type`. Lockout via axes on `username + ip`. |
| Workspaces | `Organization` (`plan_code`, `is_demo`, `ai_opt_in`), `Membership` roles Owner/Analyst/Viewer, `Invitation` (token, expiry, unique open invite), `AuditEvent` (org nullable, scrubbed detail). `WorkspaceMiddleware` sets `request.membership` / `request.organization`; decorators `workspace_required`, `owner_required`, `worker_required`; `audit()` helper. | `organizations/` | Good base for company side. Invitation pattern is reusable for staff invitations. |
| Domains & checks | `Domain` with DNS-TXT proof (expiring challenge, revalidation), `CheckRun` (queued/running/partial/complete/failed, score + coverage), `Observation` (control, result, severity, reason, observed JSON). Checks: SPF, DMARC, DKIM, DNSSEC, MX, HTTPS, redirect, TLS trust, TLS expiry, HSTS, 4 headers, RDAP domain expiry. `netguard` blocks private/reserved targets. | `domains/`, `domains/checks/`, `domains/runner.py`, `domains/controls.py` | Checks are **hard-wired** in `runner.live_results`; see contradiction C2. Verification does **not** queue a run (SC1 gap). |
| Findings | `Finding` (fingerprint dedupe, status machine, `source` = check/provider/imported), `FindingEvent`, `RiskException`, recheck, CSV export, scoring. | `findings/` | Needs `source=PENTEST`, `confirmed` flag, link to `ScanReport` (later phases). |
| Integrations | `ProviderConnection` (Cloudflare, Microsoft 365) with AES-256-GCM encrypted credentials, fixture mode, `ProviderSnapshot`. M365 uses MSAL with scope `SecurityEvents.Read.All` (Secure Score). | `integrations/` | No mail scopes, no Google. F2 needs a new connector family (see C4). |
| Reviews | In-memory suspicious email/invoice analyzer (`reviews/analyzer.py`, 267 lines), `ReviewCase`, `ReviewEvent`; nothing stored. | `reviews/` | Reusable as F2 BEC signal and F2c triage target. |
| AI | `core/ai.py`: DeepSeek only, one purpose (finding explanation), global `AIBudget` (USD 5, kill switch, reserve/settle), `AIRequest` log, cache by payload hash (global, not per org), per-user daily limit, catalog fallback. | `core/ai.py`, `core/models.py` | Gateway refactor is Phase 0. Cache is cross-tenant (fine today because the payload has no customer data; unsafe for future purposes). |
| Jobs | DB `Job` table with handler registry, dedupe key, retries with backoff, `run_worker`, `schedule_jobs`, stale recovery; `scheduler.schedule_due`. | `core/jobs.py`, `core/scheduler.py`, `core/management/commands/` | Reuse for SLA timers, scans, polling. |
| Billing | **Plans are a frozen dataclass catalog** (`billing/plans.py`: free 0, essential 49, business 149 SAR), feature map in `billing/entitlements.py` (`has_feature`, limits). Moyasar subscriptions, checkout orders, webhook dedupe, demo simulation. | `billing/` | No `Plan` DB model (see C1). No marketplace payments. |
| Notifications | In-app `Notification`, `Delivery` (email/Telegram), per-membership preferences. | `notifications/` | Keyed to `Membership`; staff and consultants have no membership → needs user-level preferences later. |
| Reports | HTML/PDF snapshot reports. | `reports/` | Reuse for scan report. |
| UI | `base.html` / `app_base.html` / `auth_base.html`; `static/css/hisn.css` (125 lines: emerald/sand/charcoal, light + dark), `static/js/hisn.js` (theme toggle). Partials: navbar, app nav, footer, form, messages, pagination, plan card, badges, empty state. Landing (`core/home.html`) is a 27-line hero with no pricing; separate `/pricing/` page. IBM Plex Sans Arabic loaded from **Google Fonts CDN**. | `templates/`, `static/` | Token system, landing v2, sign-up chooser, shells are Phase 0.5. |
| i18n | Arabic default (`LANGUAGE_CODE="ar"`), `DefaultLanguageMiddleware` ignores `Accept-Language` until a cookie exists; 892 strings translated. | `locale/ar/` | All new strings need AR + EN. |
| Tests | **136** tests across 10 apps, all passing locally (section 8). | `*/tests.py` | Phase 0 must keep all 136 green. |
| Admin | Default `admin.site` at `DJANGO_ADMIN_URL`. Any `is_staff=True` user can log in. | `config/urls.py` | Spec: "Django admin stays for superusers only" → must be tightened (Phase 0). |

## 2. Contradictions between the spec and the code (or between rules)

| ID | Contradiction | Impact | Proposed resolution |
| --- | --- | --- | --- |
| **C1** | §7.2 says plan cards are "rendered from the `Plan` model (prices are never hard-coded)". There is **no `Plan` model**; plans are a Python dataclass catalog in `billing/plans.py`, and Moyasar plan IDs come from the environment. | Phase 0.5 landing/pricing; D8, D10. | **[ASSUMPTION A-0.5-1]** Treat `billing/plans.py` as "the Plan model": one place, never duplicated in templates. Extend the dataclass with `best_for`, `highlights` (≤5), `is_featured`, `yearly_amount_halalas=None`, and a `FEATURE_MATRIX` for the compare table. A DB-backed `Plan` (editable by platform admin) is deferred until D8/D10 are answered. **Needs product-owner confirmation (Q1).** |
| **C2** | §6 F1 says new checks are "registered in `domains/checks/registry.py`". That file is the **RDAP domain-registration lookup**, not a check registry. Checks are called directly from `domains/runner.live_results`. | Phase 1. | Create a real registry (`domains/checks/__init__.py` `register()` + `REGISTRY`) in Phase 1; leave `registry.py` as RDAP (or rename it `rdap.py` in the same phase). Not touched in Phase 0. |
| **C3** | §6 F1 lists MTA-STS among "existing email-auth checks". It **does not exist** (existing: SPF, DKIM, DMARC, DNSSEC, MX). | Phase 1 scope grows by one check. | Add MTA-STS (+ TLS-RPT) as a new Phase-1 check. |
| **C4** | The existing Microsoft 365 connection uses `SecurityEvents.Read.All` for Secure Score. F2 needs `Mail.Read` / `Mail.ReadWrite` **application** permissions with admin consent, scoped by an Exchange application access policy / RBAC for Applications. Google Workspace has no connector at all. | Phase 5. | Separate `mailguard` connector (own app registration or incremental consent), not a change to the Secure Score connection. |
| **C5** | **Rule conflict.** `readiness.md` "Rules that stay in force": *"Customer infrastructure is read only. HISN never changes settings for a customer."* and *"Message text … never stored or sent to DeepSeek."* Master-prompt §4 says existing rules stay in force, yet F2 Flag/Quarantine/Block **write** to mailboxes, F1b sends **active** traffic, and §4 rule 4 sends extracted features + a redacted excerpt to the AI. | Phases 5–7 (not 0/0.5). Per §12 rule 4, "the rule wins: stop and report". | **Reported here; not blocking Phases 0/0.5.** Proposed amendment for the product owner (Q2): "Read-only by default. Writes happen only in a mode the Owner chose, with explicit consent, never hard-delete. Message *content* is never stored; only extracted features (rule 4) may reach the AI." |
| **C6** | §7.3 company sign-up has "3 fields only (email, password, company name)". Today: username + email + password ×2, then a separate workspace page. Login is by username; axes locks on `username`. | Phase 0.5 (UX3). | **[ASSUMPTION A-0.5-2]** Keep the `username` column (no `USERNAME_FIELD` swap — too risky with axes and existing users). New sign-ups set `username` from the email (normalised; suffix on collision). Add an email-or-username auth backend; login field is labelled "Email". One password field with show/hide, no confirm field. Company name creates the workspace in the same transaction. |
| **C7** | §7.1 rule 8 (LCP < 2.5 s, Lighthouse ≥ 90) and PDPL (§4 rule 8) vs. fonts loaded from Google Fonts CDN (sends every visitor IP to Google; blocking CSS). | Phase 0.5. | Self-host IBM Plex Sans Arabic (WOFF2, subset, `font-display: swap`) through WhiteNoise. Font license is OFL — OK to bundle. |
| **C8** | §4 rule 7 "staff see customer data only through a queue item" vs. Django admin, where any `is_staff` user sees everything. | Phase 0. | Restrict Django admin to `is_superuser` (custom `AdminSite.has_permission`). Console staff never get `is_staff=True`. Superusers are break-glass only, documented in readiness. |
| **C9** | AI cache (`AIRequest` lookup by `cache_key`) is **global across organizations**. Harmless for today's finding explanations (payload = control code + catalog text), but would leak across tenants for scan reports / email triage. | Phase 0 gateway. | Gateway cache key includes `purpose`, and `organization_id` for any purpose flagged `tenant_scoped=True` (default `True` for new purposes; `False` only for `finding_explain`). |
| **C10** | `Organization.ai_opt_in` (default **off**) gates all AI today. SC1/SC4 expect an AI report right after verification. | Phase 1. | Keep the opt-in; without it the scan report uses the fallback text and says so (that is exactly SC4). Ask the product owner whether scan reports should be opt-out instead (Q5). |
| **C11** | Notifications are keyed to `Membership` (preferences) — consultants and staff have no membership. | Phases 0.5 (staff invite email), 2+. | Phase 0/0.5 sends staff/consultant emails directly via `notifications.email` with no preferences; user-level preferences land in Phase 2. |
| **C12** | `User.is_staff` (Django admin flag) vs. new `account_type="staff"`. Name clash invites mistakes. | Phase 0. | Document and test: `account_type=staff` never implies `is_staff`, and vice versa. |

## 3. What has to change, per feature

### Phase 0 — Foundations (planned in [`phase-0.md`](phase-0.md))

- `core/ai.py` → provider-agnostic gateway (`purpose`, schema validation, per-purpose fallback, tenant-scoped cache, per-org budget hook) while keeping the current `explain()` API and all existing AI tests green.
- `User.account_type` (`company` | `consultant` | `staff`), data migration (existing users → `company`), never settable from public forms.
- New `staff` app: `StaffProfile`, `StaffMembership` (group + level), `StaffInvitation` (model only; the UI flow is Phase 0.5), `StaffAuditEvent` (append-only), `QueueItem` + `QueueNote` (shared queue component), `PlatformSetting`; TOTP 2FA (enrol, verify, recovery codes); shorter staff sessions; `/staff/` skeleton with dashboard.
- Plan gating hooks: extend `billing/entitlements.FEATURES` with every 2.0 feature key per §8 table; `feature_required()` decorator + `{% feature %}` template tag.
- Feature flags (`core/flags.py`) so every new surface ships dark.
- Django admin restricted to superusers.

### Phase 0.5 — Experience foundation (planned in [`phase-0.5.md`](phase-0.5.md))

- Design tokens in `hisn.css`, component partials, staff-only `/styleguide/`.
- Landing page v2 (§7.2), pricing from the plan catalog with in-place compare table.
- Sign-up chooser (company / consultant), 3-field company sign-up, consultant account step (wizard body is Phase 2).
- Staff invitation flow (accept → password → mandatory 2FA).
- Role-based login routing and the three app shells; locked-feature hints.

### F1 Scan (Phase 1)

New check registry (C2); new checks: TLS versions/chain, extended headers (Permissions-Policy, frame-ancestors), cookies, fixed sensitive-path probe (GET, rate-limited, through `netguard`), fingerprint/banner, mixed content, `security.txt`, MTA-STS (C3). `ScanReport` model with cited `observation_ids` and a validator; queue a `CheckRun` on verification (SC1); `scan_report` purpose on the gateway; fallback text (SC4). Findings already dedupe by fingerprint (SC3 mostly exists).

### F1b Pentest (Phase 7)

All new: `pentest` app, RoE (immutable), `PentestEngine` adapter + mock engine, isolated container with pinned egress, kill switch, `Finding.source=PENTEST` + unconfirmed state. Needs infrastructure the project does not have (container runtime with egress policy on the host). Engine choice D3.

### F2 Email (Phases 5–6)

All new: `mailguard` (M365 Graph + Gmail connectors, mode→scope mapping, consent upgrade/downgrade, polling job, detection pipeline, quarantine/release), `awareness` (simulation), `brandwatch` (lookalike, CT logs, breach). Reuses `integrations/crypto.py`, `reviews/analyzer.py`, jobs, notifications. C4, C5 apply.

### F3 Marketplace (Phases 2–3)

All new: `consultants` (profile, certifications, portfolio, verification request, rating), `tickets` (state machine with dual close, quotes, messages, attachments, payments, payouts, disputes). Needs private file storage for uploads (today `MEDIA_ROOT` is served by Django only in DEBUG and there is no private storage backend). Moyasar one-off payments (not subscriptions) — new code path in `billing/moyasar.py`. D4, D5.

### F4 Admin & moderation (Phase 0 skeleton, Phases 2–4 queues)

Phase 0 builds the console, roles, 2FA, audit and the queue component; the Consultant Verification queue arrives with Phase 2, Customer Service with Phases 2–3, Moderation (+ AI pre-screen) with Phase 4.

### §7 UI/UX

Today's UI is functional Bootstrap with light/dark. Missing: tokens (spacing/type/radii/shadows), `/styleguide/`, landing structure, sign-up chooser, shells per account type, locked-feature hints, self-hosted font, reduced-motion handling, View Transitions, 360/768/1440 screenshot proof, Lighthouse numbers. `readiness.md` lists "Responsive layout" as `unfinished`.

## 4. Risks

| # | Risk | Likelihood / impact | Mitigation |
| --- | --- | --- | --- |
| R1 | **TOTP library compatibility with Django 6.1** (django-otp releases track Django closely but may lag a new major). | Medium / blocks ST1 | Verify on install in Phase 0 step 1; fallback is a small in-house RFC 6238 implementation (stdlib `hmac`/`hashlib`/`secrets`) with published test vectors. Decision recorded in phase-0 assumptions. |
| R2 | **Gmail restricted scopes** (`gmail.readonly`, `gmail.modify`) require Google OAuth verification and an annual third-party security assessment (CASA) for production use. | High / blocks Google in F2 | Plan M365 first (spec already does); list Google as `blocked` with this reason in readiness. Re-verify current Google policy before Phase 5. |
| R3 | M365 `Mail.ReadWrite` application permission is tenant-wide unless limited by an application access policy / RBAC for Applications. Customers' admins may refuse. | High / F2 adoption | Setup guide + scope-limited default (Monitor = `Mail.Read`). |
| R4 | Marketplace funds holding, payouts, VAT/ZATCA e-invoicing for commission (D5) need legal review; Moyasar split/payout support uncertain. | High / Phase 3 | Phase 3 ships with mocked payouts recorded, not sent (D5 default). |
| R5 | Active pentesting legal exposure (Anti-Cyber Crime Law) and infra cost (isolated runners with egress control). | High / Phase 7 | Last phase; mock engine only until D3; RoE immutable; host proof via DNS TXT only. |
| R6 | AI budget: global USD 5 cap cannot sustain email triage (D2). | High / Phase 5 | Per-org budget hook in Phase 0 gateway; heuristics-only when spent (D2 default). |
| R7 | Large uncommitted working tree from the team (72 files changed, CI moved). Phase work on top of it can collide with teammates' edits. | Medium / merge pain | Ask the team to commit or branch their current work before Phase 0 code starts (Q7). Each phase touches few existing files. |
| R8 | Changing login to email + new routing could lock out existing users or demo accounts. | Medium / UX4 | Backend accepts email **or** username; demo login path untouched; tests for both. |
| R9 | Two parallel role systems (org roles vs staff groups) can leak rights if a helper checks the wrong one. | Medium / security | Separate decorators (`workspace_required` vs `staff_required`), separate middleware attributes, explicit negative tests both ways. |
| R10 | Scope creep in the UI phase (design polish without end). | Medium / schedule | 0.5 exit criteria are the UX ACs + screenshots; anything else goes to "Known issues". |
| R11 | Missing quality plugins (Design, Landing Page Design, OWASP Security Audit, Axe, Python Pro Review) — §7.6/§12 expect them. | Low–medium / review depth | Substitutes listed in section 6; install recommended before Phase 0.5 ends. |
| R12 | Local Python is 3.15 (project venv); CI pins 3.14. | Low | Keep CI as the reference; note version in phase reports. |

## 5. Open decisions (section 11) — defaults in use

| ID | Default applied in this plan | Needed by |
| --- | --- | --- |
| D1 | Features only to AI; Deep AI opt-in exists but off | Phase 5 |
| D2 | Global cap kept; per-org budget field exists (unset = no per-org limit beyond global); triage falls back to heuristics when spent | Phase 0 (hook), 5 (values) |
| D3 | Mock engine only | Phase 7 |
| D4 | 15 % commission, platform pays fees — stored in `PlatformSetting` from Phase 0 | Phase 3 |
| D5 | Payments mocked; payouts recorded, not sent | Phase 3 |
| D6 | 48 h / 7 days — stored in `PlatformSetting` from Phase 0 | Phase 2 |
| D7 | Teaser scan off — hero domain field only carries the domain into sign-up | Phase 0.5 |
| D8 | §8 table → encoded in `entitlements.FEATURES` | Phase 0 |
| D9 | Mocked | Phase 6 |
| D10 | Monthly only; yearly switch hidden (rendered only if any plan has `yearly_amount_halalas`) | Phase 0.5 |

## 6. Plugins and skills (§7.6, §12)

| Plugin / skill | Status in this session | How it is used / substitute |
| --- | --- | --- |
| spec-driven-dev | **Active** (agents: plan-reviewer, plan-standards, step-breakdown, implementer, final-reviewer, fact-checker). Its `write-plan` skill is **not exposed** in this session. | Plans written by hand in its structure; after approval, run `sdd-plan-reviewer` + `sdd-plan-standards` on each phase plan, then `sdd-step-breakdown` → `sdd-implementer` per step, `sdd-final-reviewer` at the end. |
| frontend-design | **Active** | Load before every Phase 0.5 page (§12 rule 5). |
| Engineering | **Active** (`testing-strategy` used for these plans; `code-review` on each diff) | As §12 rule 6. |
| Security guidance plugin (pattern warnings + diff review) | **Active** | Runs on edits; plus built-in `/security-review`. |
| Design (`design-system`, `ux-copy`, `design-critique`, `accessibility-review`) | **Missing** | Substitute: frontend-design + manual text-budget checklist (§7.1 rule 2) + native-Arabic copy review by the team. |
| Landing Page Design | **Missing** | Substitute: frontend-design; landing order fixed by §7.2. |
| OWASP Security Audit | **Missing** | Substitute: `/security-review` + ASVS L2 checklist in each phase plan. |
| Axe Accessibility | **Missing** | Substitute: automated template checks (labels, `lang`/`dir`, focus) in tests + manual keyboard pass in the browser preview; an axe-core scan needs the plugin or a dev dependency (Q8). |
| Python Pro Review | **Missing** | Substitute: Engineering `code-review` + `/code-review`. |

## 7. Questions for the product owner

- **Q1 (C1, D8/D10):** Accept the code-defined plan catalog as "the Plan model" for now, or do you want a DB `Plan` editable by the platform admin in Phase 0.5?
- **Q2 (C5):** Approve the proposed amendment of the two `readiness.md` rules (read-only by default; content never stored; features-only to AI)? Needed before Phase 5/7, not before 0/0.5.
- **Q3:** May one person be both a company member and a consultant? Default here: **no** — one `account_type` per user; a consultant who also runs a company uses a second email. (Avoids conflict of interest and mixed routing.)
- **Q4:** TOTP only for staff in 2.0, or also optional for customers? Default: staff mandatory, customers not offered yet.
- **Q5 (C10):** Should AI scan reports require the existing `ai_opt_in`, or be on by default with opt-out?
- **Q6:** How is the **first** Platform Admin created? Default: `python manage.py create_platform_admin --email …` issues a one-time staff invitation (no public path).
- **Q7 (R7):** Can the team commit or branch the current uncommitted work before Phase 0 code starts?
- **Q8:** OK to add `axe-core` as a dev-only test dependency (or install the Axe plugin) for accessibility scans?

## 8. Baseline

- `python manage.py test` with the project venv (`../.venv`, Python 3.15.2, SQLite, no `.env` changes): **Found 136 tests, Ran 136, OK** in ~129 s. System check: no issues. (WeasyPrint prints a missing-Pango warning on Windows; PDF tests handle it as documented in readiness.)
- Not run here: the PostgreSQL CI job. Phase 0 exit requires the 136 tests green on PostgreSQL in CI as well.
