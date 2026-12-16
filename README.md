<div align="center">

<img src="HisnPlatform/static/img/hisn-mark.svg" alt="" width="72" height="72">

# حصن · HISN

**Find your security gaps. Close them with confidence.**

Arabic-first security follow-up for Saudi small businesses: it checks your domains and connected services,
explains each finding in plain language, and tracks every fix until a recheck proves it.

[![CI](https://github.com/Suliman-Altwaijry/HisnPlatform/actions/workflows/ci.yml/badge.svg)](https://github.com/Suliman-Altwaijry/HisnPlatform/actions/workflows/ci.yml)
![Python 3.14+](https://img.shields.io/badge/python-3.14%2B-3776AB?logo=python&logoColor=white)
![Django 6.1](https://img.shields.io/badge/django-6.1-0C4B33?logo=django&logoColor=white)
![PostgreSQL 17](https://img.shields.io/badge/postgresql-17-4169E1?logo=postgresql&logoColor=white)
![Arabic first](https://img.shields.io/badge/UI-Arabic%20%7C%20English-0b5a3f)

[Quick start](#quick-start) · [Features](#features) · [Architecture](#architecture) · [Deploying](#deploying) · [Docs](#documentation) · [Roadmap](#roadmap)

</div>

---

## Why HISN

A small business owner should be able to answer three questions without a security team:

1. **What needs attention?** One score with its coverage, and the next three things to fix.
2. **Who is fixing it?** Every finding has an owner, a due date, comments and history.
3. **How do we know it is fixed?** A recheck closes the finding; nothing is marked fixed on trust.

## Features

### For companies

| | |
| --- | --- |
| **Domain checks** | Ownership proved with a DNS TXT record before any check runs. Read-only checks cover HTTPS, redirects, TLS, security headers, cookies, version disclosure, mixed content, public file exposure, security.txt, SPF, DMARC, DKIM, MTA-STS, DNSSEC, CAA and domain registration expiry, with MX context |
| **Overview** | One security score with its evidence coverage and your next three actions |
| **Findings** | Evidence, plain-language fixes, assignment, due dates, comments, recheck and time-limited risk acceptance |
| **Connected services** | Read-only Cloudflare and Microsoft 365, credentials encrypted with AES-256-GCM |
| **Message review** | Suspicious email and invoice review that never stores the message |
| **Reports** | Before/after reports in HTML and PDF, plus weekly scheduled reports |
| **Alerts** | In-app, email and Telegram, with per-person preferences |
| **Teams** | Workspaces with Owner, Analyst and Viewer roles, invitations and an audit log |
| **Plans** | Free, Essential and Business through Moyasar subscriptions |

### For the HISN team

- **Staff console** at `/staff/`: invitation-only staff, groups with Team Lead and Agent levels, mandatory TOTP two-factor with recovery codes
- **Shared work queues** for consultant verification, customer service and moderation, with SLA tracking
- **Platform settings** and an append-only staff audit log
- **Consultant accounts** with their own area at `/consultant/` (profiles and marketplace on the [roadmap](#roadmap))

### Built in from the start

- **Arabic first:** right-to-left Arabic and left-to-right English, light and dark themes, self-hosted IBM Plex Sans Arabic
- **One AI gateway** for every feature: schema-checked answers, fallback text, per-workspace budgets and a hard monthly ceiling
- **Labeled demo workspace** that makes no network calls, sends nothing and charges nothing
- **Security:** Content Security Policy with no inline code, login lockout (django-axes), rate limits on a shared cache, HTTPS and secure cookies in production, and deploy checks that refuse to start on unsafe settings

## Quick start

Requires Python 3.14+. SQLite is used when `POSTGRES_DB` is empty.

**Windows PowerShell**

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Set-Location HisnPlatform
Copy-Item .env.example .env
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

**Linux or macOS**

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cd HisnPlatform && cp .env.example .env
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

Then open http://localhost:8000 and choose **Demo** to enter as an owner, analyst or viewer.

Set `DJANGO_SECRET_KEY` in `.env` before anything beyond a quick look:

```bash
python -c "import secrets; print(secrets.token_urlsafe(50))"
```

Checks, syncs, alerts and reports run in a worker. Start it in a second terminal, or set `HISN_JOBS_RUN_INLINE=true` while developing:

```bash
python manage.py run_worker
```

### Docker Compose

Web app, worker, PostgreSQL 17 and [Mailpit](https://mailpit.axllent.org/) for captured email. Run from `HisnPlatform/`:

```bash
docker compose up --build
docker compose exec web python manage.py seed_demo
```

App: http://localhost:8000 · Mailpit: http://localhost:8025

### Useful commands

| Command | What it does |
| --- | --- |
| `python manage.py seed_demo` | Loads the labeled demo workspaces and users |
| `python manage.py run_worker` | Runs background jobs and scheduled work |
| `python manage.py create_platform_admin --email you@example.com` | Issues the one-time invitation for the first staff admin |
| `python manage.py moyasar_create_plans` | Creates the paid plans in Moyasar and prints their IDs |
| `python manage.py check --deploy` | Lists every unsafe or missing production setting |

## Architecture

```mermaid
flowchart LR
    U[Company users] --> W[Django web<br/>gunicorn]
    S[HISN staff<br/>2FA] --> W
    W --> DB[(PostgreSQL)]
    W --> Q[[Job table]]
    Q --> R[Worker<br/>run_worker]
    R --> DNS[DNS, TLS and HTTP checks]
    R --> P[Cloudflare · Microsoft 365]
    W --> M[Moyasar checkout]
    W --> AI[AI gateway<br/>with fallback]
```

| Layer | Choice |
| --- | --- |
| Framework | Django 6.1, server-rendered templates, HTMX 2.0 |
| UI | Bootstrap 5.3 (RTL and LTR builds), self-hosted IBM Plex Sans Arabic |
| Database | PostgreSQL 17, SQLite for quick local runs |
| Jobs | Database job table with row locking and a long-running worker |
| Security | django-axes, django-otp (TOTP), AES-256-GCM for stored credentials, Content Security Policy |
| Static files | WhiteNoise with hashed, compressed files |
| PDF | WeasyPrint |
| Payments | Moyasar subscriptions with hosted checkout |

<details>
<summary>Project layout</summary>

The Django project lives in `HisnPlatform/`; `requirements.txt` is at the repository root.

```
config/          settings, URLs, WSGI, container health check
core/            public pages, overview, AI gateway, flags, jobs, deploy checks
accounts/        users, sign-up and sign-in, routing by account type
organizations/   workspaces, memberships, roles, tenancy
domains/         domains, ownership proof, checks and check runs
findings/        findings, scoring, assignment, history
integrations/    Cloudflare and Microsoft 365 connectors
reviews/         suspicious message and invoice review
reports/         report snapshots, HTML and PDF
notifications/   in-app, email and Telegram alerts
billing/         plans, entitlements, Moyasar subscriptions
staff/           staff console, 2FA, queues, staff audit
consultants/     consultant area
templates/       layouts, partials and pages
static/          CSS, JavaScript, fonts and icons
locale/          Arabic translations
docs/            stories, UML, wireframes, specs, runbook
```

</details>

## Configuration

Every setting is listed with a safe placeholder in [`HisnPlatform/.env.example`](HisnPlatform/.env.example). Never commit `.env`.

<details>
<summary>Main settings</summary>

| Variable | Purpose |
| --- | --- |
| `HISN_ENV` | `local`, `test`, `staging` or `production` |
| `DJANGO_SECRET_KEY` | Required, long and random |
| `DJANGO_DEBUG` | `true` only for local development |
| `DJANGO_ALLOWED_HOSTS` / `DJANGO_CSRF_TRUSTED_ORIGINS` | Your host names |
| `DJANGO_ADMIN_URL` | Path of the Django admin; change it from `admin/` in production |
| `HISN_SITE_URL` | Public address used in emails and invitation links |
| `POSTGRES_*` | PostgreSQL connection; leave `POSTGRES_DB` empty for SQLite |
| `CREDENTIALS_ENCRYPTION_KEY` | 32-byte URL-safe base64 key for stored credentials and staff 2FA secrets |
| `EMAIL_*` | SMTP settings |
| `MOYASAR_*` | Billing keys and plan IDs |
| `MICROSOFT_*` | Microsoft identity app registration |
| `DEEPSEEK_*` | Optional AI explanations, off by default |
| `HISN_FLAGS_ON` / `HISN_FLAGS_OFF` | Feature flags, e.g. `landing_v2` |
| `HISN_DEMO_MODE` | Labeled demo workspace; refused in production |
| `HISN_SECURITY_CONTACT` | Serves `/.well-known/security.txt` |
| `HISN_CSP_REPORT_ONLY` | Report Content Security Policy problems without blocking |

</details>

## Testing

```bash
cd HisnPlatform
python manage.py test
```

284 tests cover tenancy, roles, checks, findings, billing, staff 2FA and queues, routing, translations (including the placeholder checks `msgfmt` runs), the Content Security Policy and deploy checks. CI runs them on PostgreSQL, then builds the Docker image and loads pages with production settings.

## Deploying

The Docker image runs migrations, creates the cache table and runs `check --deploy` before gunicorn starts, and it reports health at `/healthz/`.
The step-by-step runbook (settings, first start, releases, backups and restore, what to do when something breaks) is in [`HisnPlatform/docs/deploy.md`](HisnPlatform/docs/deploy.md).

## Documentation

| Document | What it covers |
| --- | --- |
| [Readiness](HisnPlatform/docs/readiness.md) | What is proven, and what still needs live credentials |
| [Production readiness](HisnPlatform/docs/specs/production-readiness.md) | Production checklist with evidence |
| [Deployment runbook](HisnPlatform/docs/deploy.md) | Running HISN in production |
| [HISN 2.0 spec](HisnPlatform/docs/master-prompt.md) | Product spec and phased plan |
| [Phase 0](HisnPlatform/docs/specs/phase-0.md) · [Phase 0.5](HisnPlatform/docs/specs/phase-0.5.md) | Phase specs and implementation notes |
| [User stories](HisnPlatform/docs/user-stories.md) | Stories and acceptance criteria |
| [UML](HisnPlatform/docs/uml.md) | Models and flows |
| [Wireframes](HisnPlatform/docs/wireframes/README.md) | Screen designs |
| [Course requirements](HisnPlatform/docs/requirements.md) | Requirement checklist |

## Roadmap

| Phase | Scope | Status |
| --- | --- | --- |
| 0 | Foundations: AI gateway, account types, staff console with 2FA, queues, plan gating, feature flags | ✅ Done |
| 0.5 | Experience: landing and pricing, sign-up for companies and consultants, role-based app shells | ✅ Done |
| 1 | AI scan report for websites | ✅ Done |
| 2–3 | Consultant marketplace, then paid consultations with Moyasar, refunds and manual bank-transfer payouts | ✅ Done |
| 4 | Content moderation with an AI pre-screen and appeals | ✅ Done |
| 5–6 | Email protection for Microsoft 365 and Google, report-phish, phishing simulation, lookalike domains and breach alerts (Have I Been Pwned) | ✅ Done |
| 7 | Pentest agent: signed rules of engagement, kill switch, OWASP ZAP engine in its own container | ✅ Done |

### Known limitations

- Moyasar, Microsoft 365, Google Workspace, Cloudflare, Telegram, DeepSeek, Have I Been Pwned and OWASP ZAP are built and tested against mocks; none has been proven with live credentials yet. Until they are configured, HISN shows them as unavailable and never fakes a success. Demo workspaces always use the mocks.
- Consultant payouts are paid by hand: a platform admin downloads the transfer list, pays by bank transfer and records the reference. VAT and ZATCA invoicing still need legal review.
- Pentests on CDN-hosted sites may stop early, because any DNS answer outside the addresses pinned at the start ends the run.
- PDF export needs the Pango libraries included in the Docker image; on Windows without them the report page offers printing instead.

## Contributing

1. Branch from `main` and keep branches short.
2. Run `python manage.py test` and `python manage.py makemigrations --check` before opening a pull request.
3. Ask the other developer for a review; CI must pass.
4. One migration owner per app at a time.
5. Keep secrets, `.env`, databases, customer data and local AI-agent folders out of Git.

## Security

Please report vulnerabilities privately to the maintainers rather than opening a public issue. Production deployments publish their contact at `/.well-known/security.txt`.

## Credits

IBM Plex Sans Arabic is used under the [SIL Open Font License](HisnPlatform/static/fonts/OFL-LICENSE.txt).
