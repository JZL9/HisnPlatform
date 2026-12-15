# حصن HISN

HISN helps Saudi small businesses answer three questions in Arabic or English: what needs attention, who is fixing it, and how we know it was fixed. It checks verified domains and read-only connected services, explains findings in plain language, and tracks each fix until a recheck confirms it.

## Features

- Arabic-first RTL and English LTR layout, light and dark theme
- Accounts with email verification, password reset and login lockout
- Company workspaces with Owner, Analyst and Viewer roles, invitations and an audit log
- Domain ownership proof through a DNS TXT record before any check runs
- Read-only email, web and DNS checks with a score that shows its coverage
- Findings with evidence, plain-language fixes, assignment, due dates, comments, recheck and time-limited risk acceptance
- Read-only Cloudflare and Microsoft 365 connections with encrypted credentials and labeled sample data
- Suspicious email and invoice review that never stores the message and asks for independent confirmation of payment changes
- Before/after reports in HTML and PDF, plus weekly scheduled reports
- In-app, email and Telegram alerts with per-person preferences
- Free, Essential and Business plans through Moyasar subscriptions
- Optional DeepSeek explanations with a USD 5 hard ceiling and built-in fallback text
- Labeled demo workspace that makes no network checks, sends nothing and charges nothing
- Staff console at `/staff/` (HISN 2.0, Phase 0): invitation-only staff with groups and Team Lead / Agent levels, mandatory TOTP two-factor sign-in with recovery codes, shared work queues, platform settings and an append-only staff audit log
- One AI gateway for every feature, with schema-checked answers, fallback text and per-workspace budgets

What is proven and what still needs live credentials is listed in [HisnPlatform/docs/readiness.md](HisnPlatform/docs/readiness.md).

## User stories

[HisnPlatform/docs/user-stories.md](HisnPlatform/docs/user-stories.md)

## UML

[HisnPlatform/docs/uml.md](HisnPlatform/docs/uml.md)

## Wireframes

[HisnPlatform/docs/wireframes/README.md](HisnPlatform/docs/wireframes/README.md)

## Course requirements

[HisnPlatform/docs/requirements.md](HisnPlatform/docs/requirements.md)

---

## Tech stack

| Part | Choice |
| --- | --- |
| Language | Python 3.14 or newer |
| Framework | Django 6.1.4 |
| Database | PostgreSQL 17 (SQLite fallback for quick local runs) |
| Templates | Django templates with inheritance and partials |
| CSS | Bootstrap 5.3.9 (RTL and LTR builds) from jsDelivr |
| Interactions | HTMX 2.0.11 |
| Static files | WhiteNoise |
| Settings | python-dotenv |
| PDF | WeasyPrint |
| Security | django-axes, cryptography (AES-256-GCM) |
| Microsoft sign-in | MSAL |
| Jobs | Database job table with `run_worker` |

## Project layout

The Django project lives in the `HisnPlatform/` folder. `requirements.txt` stays at the repository root.

```
config/          settings, root URLs, WSGI and ASGI
core/            public pages, overview, shared helpers
accounts/        custom user, sign up, sign in, profile
organizations/   companies, memberships, roles, team
domains/         domains, ownership challenges, checks
findings/        findings, assignment, status history
integrations/    Microsoft 365 and Cloudflare connections
reviews/         suspicious message and invoice review
reports/         report snapshots and exports
notifications/   in-app and external alerts
billing/         plans and subscriptions
templates/       base layouts, partials and page templates
static/          CSS, JavaScript and images
locale/          translation catalogs
docs/            user stories, UML, wireframes, checklists
```

## Local setup on Windows PowerShell

```powershell
python -m venv .venv
```

```powershell
Set-Location HisnPlatform
```

```powershell
..\.venv\Scripts\Activate.ps1
```

```powershell
pip install -r ..\requirements.txt
```

```powershell
Copy-Item .env.example .env
```

Set `DJANGO_SECRET_KEY` in `.env` to a long random value:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(50))"
```

```powershell
python manage.py migrate
```

```powershell
python manage.py seed_demo
```

```powershell
python manage.py runserver
```

In a second terminal, start the job worker (checks, syncs, alerts and scheduled reports):

```powershell
python manage.py run_worker
```

Set `HISN_JOBS_RUN_INLINE=true` in `.env` to run jobs right away without the worker during development.

Generate `CREDENTIALS_ENCRYPTION_KEY` (32 bytes, URL-safe base64):

```powershell
python -c "import base64, os; print(base64.urlsafe_b64encode(os.urandom(32)).decode())"
```

## Local setup on Linux or macOS

```bash
python3 -m venv .venv
source .venv/bin/activate
cd HisnPlatform
pip install -r ../requirements.txt
cp .env.example .env
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

## Docker Compose

Runs the web app, the job worker, PostgreSQL and Mailpit for local mail capture. Run it from the `HisnPlatform/` folder.

```powershell
docker compose up --build
```

```powershell
docker compose exec web python manage.py seed_demo
```

- App: http://localhost:8000
- Mailpit inbox: http://localhost:8025

## Environment variables

Every variable is listed in [HisnPlatform/.env.example](HisnPlatform/.env.example) with a safe placeholder. Never commit `.env`.

| Variable | Purpose |
| --- | --- |
| `HISN_ENV` | `local`, `test`, `staging` or `production` |
| `HISN_DEMO_MODE` | Enables the labeled demo workspace; refused in production |
| `HISN_DEMO_PASSWORD` | Optional password for the demo users; empty means demo entry only through the demo page |
| `HISN_JOBS_RUN_INLINE` | Run jobs immediately after each request instead of in the worker |
| `SQLITE_PATH` | Optional SQLite file location when `POSTGRES_DB` is empty |
| `CREDENTIALS_ENCRYPTION_KEY` | 32-byte URL-safe base64 key that encrypts provider tokens |
| `TELEGRAM_BOT_TOKEN` | Optional Telegram alerts |
| `DJANGO_SECRET_KEY` | Required |
| `DJANGO_DEBUG` | `true` only for local development |
| `DJANGO_ALLOWED_HOSTS` | Comma-separated host names |
| `POSTGRES_*` | PostgreSQL connection; leave `POSTGRES_DB` empty to use SQLite |
| `PUBLIC_ASSETS_URL` | CDN or cloud storage base URL for large public images and videos |
| `EMAIL_*` | SMTP settings |
| `MOYASAR_*` | Billing keys and plan IDs per environment |
| `MICROSOFT_*` | Microsoft identity app registration |
| `DEEPSEEK_*` | Optional explanations, off by default, USD 5 hard ceiling |

## Testing

```powershell
python manage.py test
```

## Contributing

- Branch from `main`, keep branches short, open a pull request and ask the other developer to review.
- One migration owner per app.
- Commit and push at least once at the end of each working day.
- Keep secrets, `.env`, databases and customer data out of Git.

## Limitations

- Nothing has been proven against live Moyasar, Microsoft 365, Cloudflare, Telegram or DeepSeek yet. Those paths are built and tested with mocks, and stay unavailable until credentials are set. HISN never shows a fake success in their place.
- PDF export needs the Pango libraries that ship in the Docker image. On Windows without them, the report page offers printing instead.
- The responsive layout still needs a manual check at 360, 768 and 1440 px.

Full status: [HisnPlatform/docs/readiness.md](HisnPlatform/docs/readiness.md).
