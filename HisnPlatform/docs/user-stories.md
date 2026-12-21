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
| A4 | As an analyst, I want a plain-language explanation of a finding. | Uses only the control code and result; falls back to built-in guidance when unavailable; capped at USD 5 overall. | done (see S2) |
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

## HISN 2.0 — Security checks

| ID | Story | Acceptance criteria | Status |
| --- | --- | --- | --- |
| S1 | As an owner, I want a quick scan now and a full scan by plan, with a security score. | Quick scan skips private-file probes; probes for `/.env` and `/.git` run only on a proven domain; the score is weighted and shown only at 60% coverage or more; HISN never requests private or internal addresses. | done (`domains/test_scan_tiers.py`, `domains/test_surface_checks.py`) |
| S2 | As an owner, I want the scan report explained in plain Arabic or English. | AI analysis of the results with a token and budget cap; built-in explanations when AI is off, out of budget or fails, so the report always renders. | done (`domains/test_scan_report.py`, `core/test_ai_gateway.py`) |
| S3 | As an owner, I want fix steps written for my DNS provider. | Guides for Cloudflare, GoDaddy, Namecheap, Route 53, Google Cloud DNS, Azure DNS, Hostinger and Wix. | done (`findings/test_guides.py`, `domains/test_guidance.py`) |

## HISN 2.0 — Pentest

| ID | Story | Acceptance criteria | Status |
| --- | --- | --- | --- |
| PT1 | As an owner, I want to authorize a pentest before it runs. | Rules of engagement are signed for a proven domain and a time window; nothing runs outside that window; viewers cannot start runs. | done (`pentest/test_safeguards.py`) |
| PT2 | As an owner, I want the scanner to touch only my domain. | ZAP sits on an internal network; its only way out is the scope gate; the gate allows a CONNECT to the signed host on port 443 at the address pinned at run start, with a public IP and a matching SNI, and refuses everything else; refusals are recorded on the run. | done (`pentest/test_scope_gate.py`) |
| PT3 | As an owner, I want results I can act on even when a run stops early. | Partial results are kept; duplicates are merged; findings can be confirmed or dismissed; an AI summary ranks the risks with a built-in fallback. | done (`pentest/test_partial_results.py`, `pentest/test_report.py`) |
| PT4 | As a visitor of the hosted site, I want to know when results are simulated. | With `PENTEST_ENGINE=mock` the pages say the results are a simulation; the real engine needs ZAP and the gate. | done (hosted runs the simulation; live runs from Docker) |

## HISN 2.0 — Email and people

| ID | Story | Acceptance criteria | Status |
| --- | --- | --- | --- |
| E1 | As an owner, I want incoming mail checked for fraud. | Flags payment-change requests with a mismatched reply-to, lookalike senders, display-name impersonation and risky attachments; an allowlist never hides a forged sender; text inside the email cannot steer the verdict. | done (`mailguard/tests.py`) |
| E2 | As an owner, I want to train my staff with phishing practice. | The owner acknowledges first; every target domain must be verified or the whole list is refused; the landing page records clicks and has no form; results by department and person, including repeat clickers. | done (`awareness/tests.py`) |
| E3 | As an owner, I want to know when someone registers a name like mine. | Typos, look-alike letters and TLD swaps are watched, plus certificate transparency; an alert is sent once per stage, not daily. | done (`brandwatch/tests.py`) |
| E4 | As an owner, I want to hear when my domain appears in a data breach. | One alert per new breach; secrets are discarded; only verified domains of this workspace. | done (`breaches/tests.py`) |
| E5 | As an employee, I want my browser to warn me on suspicious sites. | The HISN Site Guard extension activates with a key and a seat; trusted sites and their subdomains are never warned; access follows the subscription. | done (`extension/tests.py`) |

## HISN 2.0 — Consultants

| ID | Story | Acceptance criteria | Status |
| --- | --- | --- | --- |
| C1 | As an owner, I want to request help from a verified consultant. | Directory of verified consultants with ratings; a ticket goes to one consultant; payment is taken before work starts; 20% commission on payout. | done (`tickets/tests.py`, `tickets/test_payouts.py`) |
| C2 | As a consultant, I want an overview of my work when I sign in. | Verified consultants land on the overview; counts of new, in progress, awaiting confirmation and solved; what waits for my reply; earnings owed and paid; my rating. | done (`tickets/test_consultant_workspace.py`) |
| C3 | As a consultant, I want to accept a request from the conversation. | Accept with a fixed quote or decline; the chat opens only after the client pays; payment stays on the ticket page. | done (`tickets/test_consultant_workspace.py`) |
| C4 | As a consultant or owner, I want one inbox of conversations, one per ticket. | List beside the chat with a "your turn" marker; refreshes every 10 seconds and pauses while typing; viewers read but cannot write; another consultant's ticket returns 404. | done (`tickets/test_consultant_workspace.py`) |
| C5 | As the platform, I want reviews and messages kept civil. | Abusive Arabic or English text is held for a person, never deleted by AI alone; payment outside HISN is always held; hiding or deleting needs a reason and is audited. | done (`moderation/tests.py`) |

