<div align="center">

<img src="HisnPlatform/static/img/hisn-mark.svg" alt="HISN logo" width="80" height="80">

# حصن · HISN

### Find your security gaps. Close them with confidence.

An Arabic-first security platform for Saudi small businesses. HISN checks your domains, email and
connected services, explains every finding in plain language, shows you how to fix it step by step,
and keeps checking until the fix is proven.

[![CI](https://github.com/Suliman-Altwaijry/HisnPlatform/actions/workflows/ci.yml/badge.svg)](https://github.com/Suliman-Altwaijry/HisnPlatform/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.14%2B-3776AB?logo=python&logoColor=white)
![Django](https://img.shields.io/badge/django-6.1-0C4B33?logo=django&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/postgresql-17-4169E1?logo=postgresql&logoColor=white)
![HTMX](https://img.shields.io/badge/htmx-2.0-3366CC)
![Tests](https://img.shields.io/badge/tests-700%2B%20passing-2ea44f)
![Languages](https://img.shields.io/badge/UI-العربية%20%7C%20English-0b5a3f)

[Quick start](#-quick-start) •
[Features](#-features) •
[Demo](#-the-demo) •
[Architecture](#-architecture) •
[Configuration](#-configuration) •
[Deploying](#-deploying) •
[Docs](#-documentation)

<br>

<img src="HisnPlatform/docs/screenshots/home.jpg" alt="HISN home page in Arabic, night theme: a fortress wall lit by a flashlight showing a crack the attacker sees, next to the domain scan box" width="820">

</div>

---

## 💡 Why HISN

Most small businesses in Saudi Arabia have no security team. Their owners still need to answer three questions:

| | Question | How HISN answers it |
| --- | --- | --- |
| 1 | **What needs attention?** | One score out of 100, how much evidence it rests on, and the next three things to do |
| 2 | **Who is fixing it?** | Every finding has an owner, a due date, comments, history and a step-by-step guide for *your* DNS provider |
| 3 | **How do we know it is fixed?** | A recheck closes the finding. Nothing is marked fixed on trust |

## ✨ Features

<table>
<tr>
<td width="50%" valign="top">

### 🛡️ Monitor

- **Quick scan** of any domain without proof of ownership (18 read-only checks, a daily limit by plan, no alerts)
- **Proof of ownership** by a DNS TXT record or a file at `/.well-known/hisn-verify.txt`: the file unlocks monitoring, DNS also unlocks the pentest
- **Domain checks** after ownership proof: HTTPS, TLS, redirects, security headers, cookies, mixed content, exposed files, `security.txt`, SPF, DMARC, DKIM, MTA-STS, DNSSEC, CAA and expiry
- **Connected services** read-only: Cloudflare and Microsoft 365, credentials sealed with AES-256-GCM
- **Email protection** for Microsoft 365 and Gmail mailboxes, with a report-phish button
- **Lookalike domains** and **breach alerts** (Have I Been Pwned)
- **AI scan report** for websites, through one budgeted AI gateway
- **Pentest reporting** with signed rules of engagement and a kill switch. The scope gate restricts outbound TLS connections to signed hosts and pinned addresses. Live runs with excluded HTTPS paths are refused.
- **Pentest analysis** in plain language (problem, impact, fix steps), partial results when a safety stop ends a run, and repeat findings linked instead of duplicated

</td>
<td width="50%" valign="top">

### 🔧 Fix

- **Findings** with evidence, plain-language fixes, assignment, due dates, comments and time-limited risk acceptance
- **Fix-it guides** written for the provider you use: Cloudflare, GoDaddy, Namecheap, Route 53, Google Cloud DNS, Azure DNS, Hostinger and Wix
- **Consultant marketplace** with verified experts (with photos), fixed quotes paid through Moyasar, ratings, refunds and payouts
- **Message and invoice review** that never stores the message

</td>
</tr>
<tr>
<td valign="top">

### 👥 Train and protect people

- **Phishing simulations** with click and report rates on the dashboard
- **HISN Site Guard**, a Manifest V3 browser extension for Chrome and Edge: activated with a key, seats set by plan, four warning levels from *safe* to *dangerous*

</td>
<td valign="top">

### 📈 Stay on track

- **Overview** with the score, a 12-week trend and issues by priority
- **Getting-started list** that ticks itself off from the workspace's real state
- **Sunday summary email**: score against last week, what was fixed, what to do next
- **Reports** in HTML and PDF, weekly scheduled reports
- **Alerts** in the app, by email and on Telegram

</td>
</tr>
</table>

<table>
<tr>
<td width="50%"><img src="HisnPlatform/docs/screenshots/overview.jpg" alt="HISN overview in Arabic, night theme: security score 86, the next three actions, a 12-week trend and open issues by priority"></td>
<td width="50%"><img src="HisnPlatform/docs/screenshots/pentest.jpg" alt="A finished pentest run in Arabic with the analysis of its results: what the problem is, what can go wrong and how to fix it"></td>
</tr>
<tr>
<td align="center"><sub>Overview: score, next steps and trend</sub></td>
<td align="center"><sub>A pentest run and the analysis of its results</sub></td>
</tr>
</table>

<div align="center">
<img src="HisnPlatform/docs/screenshots/fix-guide.jpg" alt="A finding in Arabic, light theme, with numbered fix steps and the evidence from the first and last check" width="820">
<br><sub>A finding with its fix steps and evidence (Arabic, day theme)</sub>
</div>

### 🔐 Security of the platform itself

- **Two-step sign-in** with an authenticator app for companies and consultants; **mandatory** for HISN staff, with single-use recovery codes
- **Login lockout** (django-axes) and rate limits on a shared cache
- **Strict Content Security Policy**: no inline scripts or styles anywhere
- **Tenant isolation** checked by tests, roles of Owner, Analyst and Viewer, and an append-only staff audit log
- **Scope gate** for real pentests: the scanner uses an isolated Docker network and the gate closes active tunnels at revocation or expiry.
- **Read-only by design**: HISN never changes a customer's settings, never collects card details and never sends message text to an AI
- **Deploy checks** that refuse to start with unsafe production settings

### 🏢 For the HISN team

A staff console at `/staff/` with invitation-only accounts, Team Lead and Agent levels, shared work queues
with SLAs (consultant verification, customer service, moderation), content moderation with an AI
pre-screen and appeals, payout management and platform settings.

### 🎨 Made for Arabic speakers

- Right-to-left Arabic first, English second, with the full interface translated
- **Hisn Noir** design in black and silver: night is the *attacker's eye* (stars and shooting stars), day is the *defender's eye*, with a button to pause the motion
- A home page **wall with a flashlight**: move it to find the cracks an attacker sees, then switch to the defender's eye to see them fixed
- **About** and **Contact** pages; contact messages are saved for the team and emailed with Reply-To set to the sender
- IBM Plex Sans Arabic, Google Material Symbols icons and the official Saudi riyal symbol, placed by SAMA's guidelines
- Quick jump with <kbd>Ctrl</kbd>/<kbd>⌘</kbd> + <kbd>K</kbd>, reduced-motion support and keyboard-friendly forms

### 💳 Plans

| | Free | Essential | Business |
| --- | :---: | :---: | :---: |
| Price per month | 0 SAR | 49 SAR | 149 SAR |
| Domains | 1 | 3 | 10 |
| Browser extension seats | — | 10 | 50 |
| Quick scans per day | 1 | 5 | Unlimited |
| Pentest (DNS-proven domains) | — | — | ✓ |

Paid plans run on Moyasar subscriptions with hosted checkout. Access is granted only after HISN reads the
subscription from Moyasar on the server.

## 🚀 Quick start

> **Requirements:** Python 3.14 or newer. PostgreSQL is optional locally: HISN uses SQLite when `POSTGRES_DB` is empty.

<details open>
<summary><b>Windows (PowerShell)</b></summary>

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

</details>

<details>
<summary><b>Linux or macOS</b></summary>

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cd HisnPlatform && cp .env.example .env
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

</details>

Open **http://localhost:8000**, choose **Demo**, and enter as the owner, analyst or viewer.

On Windows, you can present the real Site Guard extension without installing it in your everyday browser:
start HISN on `127.0.0.1:8000`, then double-click **Launch HISN Demo.cmd** in the project root. This opens
Brave with a fresh demo profile and Site Guard preloaded but switched off. Enter the demo, open **Browser
extension** in the workspace sidebar and click **Add to browser**: Site Guard links itself to the workspace in
one click. Then open Site Guard from the toolbar and choose **Test warnings** to show each warning, with the
workspace's company mark, message, Report to IT button and blocking (set under **Customize the warning**).
Browsers do not let a website install an extension by itself, so outside the demo the button only works once
Site Guard is on the Chrome Web Store or Edge Add-ons. Each launch starts fresh; run
`scripts\launch_extension_demo.py --keep-profile` to reuse the last profile. Close the demo browser and run the
launcher again after changing the extension's source files. The demo profile and built extension are stored in `dist/`.

**Turn on every module.** Newer modules sit behind feature flags that are off by default. Add this line to `.env`:

```ini
HISN_FLAGS_ON=landing_v2,marketplace,scan_ai,mailguard,awareness,brandwatch,pentest,moderation,extension
```

**Before anything beyond a quick look**, set a real `DJANGO_SECRET_KEY` in `.env`:

```bash
python -c "import secrets; print(secrets.token_urlsafe(50))"
```

Checks, syncs, alerts and reports run in a background worker. Start it in a second terminal, or keep
`HISN_JOBS_RUN_INLINE=true` while developing:

```bash
python manage.py run_worker
```

### 🐳 Docker Compose

Runs the web app, the worker, PostgreSQL 17 and [Mailpit](https://mailpit.axllent.org/) to catch outgoing email. From `HisnPlatform/`:

```bash
docker compose up --build
docker compose exec web python manage.py seed_demo
```

| Service | Address |
| --- | --- |
| HISN | http://localhost:8000 |
| Mailpit (captured email) | http://localhost:8025 |

## 🎬 The demo

`seed_demo` builds a realistic, fully labeled story so every screen has something to show. Nothing in a
demo workspace touches the network, sends a message, calls an AI or charges money.

> **Dar Al-Nakheel Trading** signs up on the Business plan with two domains. Over twelve weeks the owner
> fixes SPF and DMARC, catches a fake supplier invoice, hires a verified consultant for 1,800 SAR and rates
> the work five stars, runs a phishing test for 14 staff and installs the browser extension on 11 devices.
> The security score climbs to 86. A second workspace, **Al-Rawdah Dental Clinic**, shows the Essential plan.

All names and domains are fictional and use the reserved `.example` domain.

## 🧰 Commands

| Command | What it does |
| --- | --- |
| `python manage.py seed_demo` | Creates or resets the demo workspaces and users (refused in production) |
| `python manage.py run_worker` | Runs background jobs and the scheduler continuously |
| `python manage.py run_jobs` | Runs queued jobs once and exits |
| `python manage.py schedule_jobs` | Queues the checks, syncs, reports and summaries that are due |
| `python manage.py create_platform_admin --email you@example.com` | Issues the one-time invitation for the first staff admin |
| `python manage.py moyasar_create_plans` | Creates the paid plans in Moyasar and prints their IDs |
| `python manage.py build_extension --origin https://app.example.sa` | Builds HISN Site Guard as a signed CRX or a store ZIP |
| `python manage.py escalate_stuck_tickets` | Sends overdue marketplace tickets to customer service |
| `python manage.py check --deploy` | Lists every unsafe or missing production setting |

## 🏗️ Architecture

```mermaid
flowchart LR
    U[Company users] --> W[Django web<br/>gunicorn]
    C[Consultants] --> W
    S[HISN staff<br/>2FA required] --> W
    X[Site Guard<br/>browser extension] --> API[Extension API]
    API --> W
    W --> DB[(PostgreSQL)]
    W --> Q[[Job table]]
    Q --> R[Worker]
    R --> CK[DNS, TLS and HTTP checks]
    R --> P[Cloudflare · Microsoft 365 · Gmail]
    R --> Z[OWASP ZAP<br/>isolated network]
    R --> E[Email · Telegram]
    W --> M[Moyasar]
    W --> AI[AI gateway<br/>budget and fallback]
```

| Layer | Choice |
| --- | --- |
| Framework | Django 6.1, server-rendered templates, HTMX 2.0 |
| Interface | Bootstrap 5.3 (RTL and LTR), IBM Plex Sans Arabic, Material Symbols, View Transitions |
| Database | PostgreSQL 17; SQLite for quick local runs |
| Background work | A database job table with row locking and a long-running worker |
| Security | django-axes, django-otp (TOTP), AES-256-GCM for stored secrets, Content Security Policy |
| Files and images | WhiteNoise for static files, Pillow for photo processing, WeasyPrint for PDF |
| Payments | Moyasar subscriptions and payments with hosted checkout |

<details>
<summary><b>Project layout</b></summary>

The Django project lives in `HisnPlatform/`; `requirements.txt` is at the repository root.

```text
config/          settings, URLs, WSGI
core/            public pages, overview, AI gateway, feature flags, jobs, scheduler, demo story
accounts/        users, sign-up, sign-in, two-step sign-in, routing by account type
organizations/   workspaces, memberships, roles, tenancy
domains/         domains, ownership proof, checks and check runs
findings/        findings, scoring, fix-it guides, history
integrations/    Cloudflare and Microsoft 365 connectors, encryption
mailguard/       mailbox protection for Microsoft 365 and Gmail
awareness/       phishing simulations
brandwatch/      lookalike domain monitoring
breaches/        breach alerts
pentest/         pentest agent and OWASP ZAP engine
reviews/         suspicious message and invoice review
reports/         report snapshots, HTML and PDF
notifications/   in-app, email and Telegram alerts, weekly summary
billing/         plans, entitlements, Moyasar
consultants/     consultant profiles, photos and directory
tickets/         consultations, payments, ratings, payouts
moderation/      content moderation and appeals
extension/       HISN Site Guard extension and its API
staff/           staff console, 2FA, queues, audit
templates/       layouts, partials and pages
static/          CSS, JavaScript, fonts and icons
locale/          Arabic translations
docs/            specs, stories, UML, wireframes, runbook, screenshots
```

</details>

## ⚙️ Configuration

Every setting is listed with a safe placeholder in [`HisnPlatform/.env.example`](HisnPlatform/.env.example).
**Never commit `.env`.**

<details>
<summary><b>Main settings</b></summary>

| Variable | Purpose |
| --- | --- |
| `HISN_ENV` | `local`, `test`, `staging` or `production` |
| `DJANGO_SECRET_KEY` | Required; long and random |
| `DJANGO_DEBUG` | `true` only for local development |
| `DJANGO_ALLOWED_HOSTS` / `DJANGO_CSRF_TRUSTED_ORIGINS` | Your host names |
| `DJANGO_ADMIN_URL` | Path of the Django admin; change it from `admin/` in production |
| `HISN_SITE_URL` | Public address used in emails and links |
| `POSTGRES_*` | PostgreSQL connection; leave `POSTGRES_DB` empty for SQLite |
| `CREDENTIALS_ENCRYPTION_KEY` | 32-byte URL-safe base64 key for stored credentials and two-step secrets |
| `EMAIL_*` | SMTP settings |
| `MOYASAR_*` | Billing keys and plan IDs |
| `MICROSOFT_*` | Microsoft identity app registration |
| `TELEGRAM_BOT_TOKEN` | Telegram alerts |
| `DEEPSEEK_*` | Optional AI explanations, off by default |
| `HISN_FLAGS_ON` / `HISN_FLAGS_OFF` | Turn modules on or off |
| `HISN_JOBS_RUN_INLINE` | Run jobs inside the request while developing |
| `HISN_DEMO_MODE` | Allow the labeled demo; refused in production |
| `HISN_SECURITY_CONTACT` | Serves `/.well-known/security.txt` |
| `HISN_CSP_REPORT_ONLY` | Report Content Security Policy problems without blocking |
| `EXTENSION_*_STORE_URL` | Chrome Web Store and Edge Add-ons listings for Site Guard |

Generate an encryption key with:

```bash
python -c "from integrations.crypto import generate_key; print(generate_key())"
```

</details>

<details>
<summary><b>Feature flags</b></summary>

| Flag | Module | Default |
| --- | --- | :---: |
| `staff_console` | Staff console | on |
| `landing_v2` | New landing and pricing pages | off |
| `marketplace` | Consultant directory and tickets | off |
| `scan_ai` | AI scan report | off |
| `mailguard` | Email protection | off |
| `awareness` | Phishing simulations | off |
| `brandwatch` | Lookalike domains and breach alerts | off |
| `pentest` | Pentest agent | off |
| `moderation` | Content moderation | off |
| `extension` | HISN Site Guard | off |

</details>

## 🧪 Testing

```bash
cd HisnPlatform
python manage.py test
python manage.py makemigrations --check
```

**601 tests** cover tenancy and roles, checks and scoring, findings and fix-it guides, billing and plan
changes, the marketplace and payouts, two-step sign-in, staff queues, the extension API, email
summaries, photo uploads, translations (including the placeholder rules `msgfmt` enforces), the Content
Security Policy and deploy checks. Every external service is mocked.

CI runs the suite on PostgreSQL, then builds the Docker image and loads pages with production settings.

## 📦 Deploying

The Docker image runs migrations, creates the cache table and runs `check --deploy` before gunicorn
starts, and reports health at `/healthz/`. The full runbook covers settings, the first start, releases,
backups and restore, and what to do when something breaks:
[`HisnPlatform/docs/deploy.md`](HisnPlatform/docs/deploy.md).

**Behind Cloudflare** (or a Cloudflare Tunnel), configure visitor IP handling for the authenticated ingress. [Deployment guide](HisnPlatform/docs/deploy.md#settings)

## 📚 Documentation

| Document | What it covers |
| --- | --- |
| [Readiness](HisnPlatform/docs/readiness.md) | What is proven, and what still needs live credentials |
| [Production readiness](HisnPlatform/docs/specs/production-readiness.md) | The production checklist, with evidence |
| [Deployment runbook](HisnPlatform/docs/deploy.md) | Running HISN in production |
| [Product spec](HisnPlatform/docs/master-prompt.md) | HISN 2.0 spec and phased plan |
| [Phase progress](HisnPlatform/docs/specs/phases-progress.md) | What each phase delivered |
| [User stories](HisnPlatform/docs/user-stories.md) | Stories and acceptance criteria |
| [UML](HisnPlatform/docs/uml.md) | Models and flows |
| [Wireframes](HisnPlatform/docs/wireframes/README.md) | Screen designs |
| [Course requirements](HisnPlatform/docs/requirements.md) | Requirement checklist |

## 🗺️ Status

| Phase | Scope | Status |
| --- | --- | :---: |
| 0 | AI gateway, account types, staff console with 2FA, queues, plan gating, feature flags | ✅ |
| 0.5 | Landing and pricing, sign-up for companies and consultants, role-based app shells | ✅ |
| 1 | AI scan report for websites | ✅ |
| 2–3 | Consultant marketplace and paid consultations with refunds and payouts | ✅ |
| 4 | Content moderation with an AI pre-screen and appeals | ✅ |
| 5–6 | Email protection, report-phish, phishing simulations, lookalike domains, breach alerts | ✅ |
| 7 | Pentest agent with OWASP ZAP | ✅ |
| — | Browser extension, fix-it guides, two-step sign-in, weekly summary, consultant photos | ✅ |
| — | Scan tiers and ownership proof by file, pentest analysis, scope gate, Hisn Noir design, About and Contact | ✅ |

### Known limitations

- **Live credentials.** Moyasar, Microsoft 365, Google Workspace, Cloudflare, Telegram, DeepSeek and Have I Been Pwned are built and tested against mocks, but not yet proven with live accounts. OWASP ZAP has run live behind the scope gate against a domain we own. Until they are configured, HISN shows them as unavailable and never fakes a success.
- **Extension stores.** HISN Site Guard is built and signed, but not yet published on the Chrome Web Store or Edge Add-ons.
- **Tax.** VAT and ZATCA invoicing still need legal review.
- **Pentests on CDNs** may stop early: any DNS answer outside the addresses pinned at the start ends the run.
- **PDF export** needs the Pango libraries in the Docker image; on Windows without them the report page offers printing instead.

## 🤝 Contributing

1. Branch from `main` and keep branches short-lived.
2. Run `python manage.py test` and `python manage.py makemigrations --check` before opening a pull request.
3. New text needs an Arabic translation; `core.test_i18n` fails if one is missing.
4. Ask the other developer for a review; CI must pass.
5. Keep secrets, `.env`, databases, customer data and local AI-agent folders out of Git.

## 🔒 Security

Please report vulnerabilities privately to the maintainers instead of opening a public issue.
Production deployments publish their contact at `/.well-known/security.txt`.

## 🙏 Credits

- [IBM Plex Sans Arabic](https://github.com/IBM/plex) under the [SIL Open Font License](HisnPlatform/static/fonts/OFL-LICENSE.txt)
- [Material Symbols](https://fonts.google.com/icons) by Google under the [Apache License 2.0](HisnPlatform/static/img/ICONS-LICENSE.txt)
- The Saudi riyal symbol as published by the [Saudi Central Bank (SAMA)](https://www.sama.gov.sa/en-us/currency/srs/pages/guideline.aspx)

<div align="center">
<br>
<sub>Built in Riyadh for the businesses that keep Saudi Arabia running.</sub>
</div>
