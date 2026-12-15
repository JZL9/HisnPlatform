# User stories

Roles: **Visitor**, **Owner**, **Analyst**, **Viewer**, **Platform operator**.

Status key: `done` built and covered by automated tests with fixtures or mocks, `blocked` built but not proven against the live provider.

## Visitor

| ID | Story | Acceptance criteria | Status |
| --- | --- | --- | --- |
| V1 | As a visitor, I want to read what HISN does in Arabic or English so I can decide whether to try it. | Home, how it works, pricing, privacy and terms render in both languages; Arabic is RTL, English is LTR; the choice persists. | done |
| V2 | As a visitor, I want to compare plans before paying. | Pricing shows 0, 49 and 149 SAR per month with domain and member limits. | done |
| V3 | As a visitor, I want to create a free account without a card. | Sign up creates the account, signs me in, sends an email verification link and opens workspace creation; duplicate emails are rejected regardless of case. | done |
| V4 | As a visitor, I want a guided demo with sample data. | The demo is clearly labeled and makes no network checks, sends nothing and charges nothing. | done |

## Owner

| ID | Story | Acceptance criteria | Status |
| --- | --- | --- | --- |
| O1 | As an owner, I want to recover my password by email. | A reset link is emailed for a known address; unknown addresses show the same message and send nothing; expired links are refused. | done |
| O2 | As an owner, I want to create a company workspace and invite colleagues within my plan limits. | Invites beyond the limit are refused on the server. | done |
| O3 | As an owner, I want to prove I own my domain before any check runs. | A unique, expiring DNS TXT challenge is shown; checks are refused until it is verified. | done |
| O4 | As an owner, I want a before/after report I can download. | HTML and PDF reports render Arabic correctly; another company cannot download them. | done |
| O5 | As an owner, I want to connect Cloudflare and Microsoft 365 read-only. | Connections are bound to my company and can be revoked; no write calls are made. | blocked (fixture-tested) |

## Analyst

| ID | Story | Acceptance criteria | Status |
| --- | --- | --- | --- |
| A1 | As an analyst, I want each finding to show evidence, impact and the exact fix. | Severity, asset, evidence, last checked time, guidance, assignee and due date are shown. | done |
| A2 | As an analyst, I want a recheck to decide whether an issue closes. | A passing recheck resolves; a failed or inconclusive one never closes; regressions reopen. | done |
| A3 | As an analyst, I want to review a suspicious supplier message. | Contributing warning signs are listed; raw text is discarded; a payment change recommends independent confirmation. | done |

## Viewer

| ID | Story | Acceptance criteria | Status |
| --- | --- | --- | --- |
| W1 | As a viewer, I want to see the dashboard without changing anything. | Change actions are hidden and refused on the server. | done |
| W2 | As a viewer, I want to read reports without seeing raw technical evidence. | Report and finding pages hide DNS records and settings for viewers. | done |

## More owner and analyst stories

| ID | Story | Acceptance criteria | Status |
| --- | --- | --- | --- |
| O6 | As an owner, I want to accept a risk for a limited time. | Only owners can accept; a reason and an end date of at most 180 days are required; the finding reopens when the exception ends. | done |
| O7 | As an owner, I want to subscribe to a paid plan. | Consent is recorded, the amount comes from the server, access starts only after HISN confirms the subscription with Moyasar. | blocked (sandbox keys needed) |
| O8 | As an owner, I want alerts on Telegram. | The chat is linked with a one-time code; messages contain no customer details. | blocked (bot token needed) |
| A4 | As an analyst, I want a plain-language explanation of a finding. | Uses only the control code and result; falls back to built-in guidance when unavailable; capped at USD 5 overall. | blocked (key needed), fallback done |
| A5 | As an analyst, I want to export findings to CSV. | Only this workspace; spreadsheet formulas are neutralized; the export is audited. | done |

## Platform operator

| ID | Story | Acceptance criteria | Status |
| --- | --- | --- | --- |
| P1 | As an operator, I want background jobs to survive restarts. | Jobs are stored in the database, stale ones are recovered, failures retry with backoff. | done |
| P2 | As an operator, I want scheduled checks and weekly reports. | `run_worker` runs due checks, syncs and Sunday reports. | done |

## HISN 2.0 — Phase 0 foundations

Spec: `docs/master-prompt.md`, plan: `docs/specs/phase-0.md`.

| ID | Story | Acceptance criteria | Status |
| --- | --- | --- | --- |
| ST1 | As the platform admin, I want to add staff with a specific role. | Invitation fixes group and level; TOTP 2FA before any staff page; staff see only their groups' queues. | done (`staff/tests/`) |
| ST4 | As a team lead, I want to hand out my team's queue items. | Leads assign only within their own group, only to its members; agents claim but cannot assign; every change audited. | done (`staff/tests/test_console.py`) |
| F0-AI | As the platform, I want one AI gateway for every feature. | Named purposes, schema-validated output, fallback, tenant-scoped cache, global and per-workspace budgets. | done (`core/test_ai_gateway.py`) |
| F0-AT | As the platform, I want every account to have one type. | `company`, `consultant` or `staff`; never set from a public form; `staff` only through an invitation. | done |
| F0-SA | As the platform, I want staff access to be short, audited and separate. | 30 min idle / 8 h sessions; append-only staff audit; customer data only through a queue item; org roles and staff groups never cross. | done |
| F0-PG / F0-FF | As the team, I want plan gating and feature flags ready for every new feature. | Section 8 matrix in `entitlements.FEATURES`; `feature_required`; flags default off. | done |

## HISN 2.0 — Phase 0.5 experience foundation

Plan: `docs/specs/phase-0.5.md`.

| ID | Story | Acceptance criteria | Status |
| --- | --- | --- | --- |
| UX1 | As a visitor, I want to understand HISN and its prices in seconds. | Headline of 10 words or fewer in AR and EN; one primary button in the hero; plan cards and the compare table come from the plan catalog; the table opens in place. | done behind flag `landing_v2` (`core/test_landing.py`) |
| UX2 | As a visitor, I want the domain I typed to follow me into the product. | Hero domain is cleaned, kept in the session only, offered on the overview and prefilled in "Add a domain"; invalid, private and IP values are dropped. | done (`accounts/test_signup_routing.py`) |
| UX3 | As a visitor, I want to sign up as a company or as a consultant. | Chooser with two paths; company form has 3 fields; privileged fields are ignored; consultants get no workspace. | done |
| UX4 | As any user, I want one sign-in page that takes me to my own area. | Email or username; company to `/app/`, consultant to `/consultant/`, staff to `/staff/` through 2FA; `next` only inside the account's own area. | done |
| UX5 | As a company on a smaller plan, I want to see what an upgrade unlocks without pop-ups. | Locked nav items show a lock and an Upgrade link; direct URLs return 403 with the same hint. | done (`core/test_shells.py`, `billing/test_gating.py`) |
| UX6 | As the team, we want visual proof on phones, tablets and desktops. | Screenshots at 360/768/1440 px in AR/EN, light/dark; Lighthouse for `/`. | not done (see readiness) |
| F05-3 | As an Arabic-speaking user, I want every new screen in Arabic. | No string in templates or code is missing from `locale/ar`. | done (`core/test_i18n.py`) |
