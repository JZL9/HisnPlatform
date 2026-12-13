# حصن HISN

HISN helps Saudi small businesses answer three questions in Arabic or English: what needs attention, who is fixing it, and how we know it was fixed. It checks verified domains and read-only connected services, explains findings in plain language, and tracks each fix until a recheck confirms it.

## Features

Implemented in this skeleton:

- Arabic-first RTL and English LTR layout with a persistent language switch
- Light and dark theme with a saved preference
- Registration, sign in, sign out, password reset, password change and profile
- Login-protected workspace pages: overview, domains, findings, connected services, message review, reports, notifications, team, billing and settings
- Public pages: home, how it works, pricing, privacy, terms and guided demo
- Server-side plan allowlist for Free, Essential and Business
- Automated tests for public pages, protected pages and the account flows

Planned for the pilot:

- Domain ownership proof, read-only web and email checks, findings, assignment and recheck
- Read-only Microsoft 365 and Cloudflare review
- Suspicious email and invoice review with independent verification
- Before/after reports in HTML and PDF
- Moyasar subscriptions, pending live verification

## User stories

[docs/user-stories.md](docs/user-stories.md)

## UML

[docs/uml.md](docs/uml.md)

## Wireframes

[docs/wireframes/README.md](docs/wireframes/README.md)

---

## Tech stack

| Part | Choice |
| --- | --- |
| Language | Python 3.12 or newer |
| Framework | Django 6.1.4 |
| Database | PostgreSQL 17 (SQLite fallback for quick local runs) |
| Templates | Django templates with inheritance and partials |
| CSS | Bootstrap 5.3.9 (RTL and LTR builds) from jsDelivr |
| Interactions | HTMX 2.0.11 |
| Static files | WhiteNoise |
| Settings | python-dotenv |

## Project layout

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
.\.venv\Scripts\Activate.ps1
```

```powershell
pip install -r requirements.txt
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
python manage.py runserver
```

## Local setup on Linux or macOS

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python manage.py migrate
python manage.py runserver
```

## Docker Compose

Runs the web app, PostgreSQL and Mailpit for local mail capture.

```powershell
docker compose up --build
```

- App: http://localhost:8000
- Mailpit inbox: http://localhost:8025

## Environment variables

Every variable is listed in [.env.example](.env.example) with a safe placeholder. Never commit `.env`.

| Variable | Purpose |
| --- | --- |
| `HISN_ENV` | `local`, `test`, `staging` or `production` |
| `HISN_DEMO_MODE` | Enables the labeled demo workspace; refused in production |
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

This is the starting skeleton. Integrations, billing, checks and reports are not implemented yet. See [docs/readiness.md](docs/readiness.md) for the external dependencies that still need confirmation.
