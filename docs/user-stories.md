# User stories

Roles: **Visitor**, **Owner**, **Analyst**, **Viewer**, **Platform operator**.

Status key: `done` shipped and tested, `planned` not built yet.

## Visitor

| ID | Story | Acceptance criteria | Status |
| --- | --- | --- | --- |
| V1 | As a visitor, I want to read what HISN does in Arabic or English so I can decide whether to try it. | Home, how it works, pricing, privacy and terms render in both languages; Arabic is RTL, English is LTR; the choice persists. | done |
| V2 | As a visitor, I want to compare plans before paying. | Pricing shows 0, 49 and 149 SAR per month with domain and member limits. | done |
| V3 | As a visitor, I want to create a free account without a card. | Sign up creates the account, signs me in and opens the overview; duplicate emails are rejected regardless of case. | done |
| V4 | As a visitor, I want a guided demo with sample data. | The demo is clearly labeled and makes no network checks, sends nothing and charges nothing. | planned |

## Owner

| ID | Story | Acceptance criteria | Status |
| --- | --- | --- | --- |
| O1 | As an owner, I want to recover my password by email. | A reset link is emailed for a known address; unknown addresses show the same message and send nothing; expired links are refused. | done |
| O2 | As an owner, I want to create a company workspace and invite colleagues within my plan limits. | Invites beyond the limit are refused on the server. | planned |
| O3 | As an owner, I want to prove I own my domain before any check runs. | A unique, expiring DNS TXT challenge is shown; checks are refused until it is verified. | planned |
| O4 | As an owner, I want a before/after report I can download. | HTML and PDF reports render Arabic correctly; another company cannot download them. | planned |
| O5 | As an owner, I want to connect Cloudflare and Microsoft 365 read-only. | Connections are bound to my company and can be revoked; no write calls are made. | planned |

## Analyst

| ID | Story | Acceptance criteria | Status |
| --- | --- | --- | --- |
| A1 | As an analyst, I want each finding to show evidence, impact and the exact fix. | Severity, asset, evidence, last checked time, guidance, assignee and due date are shown. | planned |
| A2 | As an analyst, I want a recheck to decide whether an issue closes. | A passing recheck resolves; a failed or inconclusive one never closes; regressions reopen. | planned |
| A3 | As an analyst, I want to review a suspicious supplier message. | Contributing warning signs are listed; raw text is discarded; a payment change recommends independent confirmation. | planned |

## Viewer

| ID | Story | Acceptance criteria | Status |
| --- | --- | --- | --- |
| W1 | As a viewer, I want to see the dashboard without changing anything. | Change actions are hidden and refused on the server. | planned |
