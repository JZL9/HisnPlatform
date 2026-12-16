# HISN 2.0 phases 1–7: progress

Source of truth: `docs/master-prompt.md` §6 (features) and §10 (phase plan). Work goes in phase order.
Rules while this runs: no push until the product owner says so; commits are allowed locally,
authored by the user with no AI attribution; never commit `.env`, `.env.*` or agent folders.

Status values: todo, in progress, done, blocked (with the reason).

| Phase | Scope | Status | Evidence / notes |
| --- | --- | --- | --- |
| 1 | F1 scan: new passive checks (TLS versions, headers incl. CSP/Permissions-Policy, cookies, exposure paths, tech banners, mixed content, security.txt, MTA-STS), AI scan report with cited observations and fallback; SC1–SC4 | done | `domains/checks/surface_checks.py`, `domains/report.py`, `ScanReport` (migration 0005); tests `domains/test_surface_checks.py`, `domains/test_scan_report.py`; checked in the demo workspace |
| 2 | F3 marketplace without money: consultant profiles, verification queue, directory, tickets with dual close, stuck rules; CN1, CN2, TK2, TK4, ST2 | done | Built by Codex CLI, verified here: `consultants/`, new `tickets/` app, behind flag `marketplace` (off). Tests pass. Not yet clicked through in the browser (flag is off in local .env). Deploy must schedule `manage.py escalate_stuck_tickets`. |
| 3 | F3 payments: quotes, Moyasar payment, commission, mocked payouts, CS outcomes; TK1, TK3, ST3 | done | Built by Codex CLI, verified here. Moyasar hosted checkout for quotes; ticket starts only after HISN fetches and matches the payment. Commission 15% (platform setting). Payouts recorded only and refunds mocked (D5 open). Hosted checkout must be enabled on the Moyasar account; not run against the sandbox yet. |
| 4 | F4b moderation: queue, AI pre-screen, appeals; MD1, MD2 | done | New `moderation/` app (flag `moderation`). AI suggests, HISN decides; AI outage holds everything; AI never deletes. Ratings and replies go through it; ticket messages can be reported. Consultant bios are covered by staff verification instead. Turn on `moderation` together with `marketplace`, or new ratings stay pending. |
| 5 | F2 email core: M365 then Google connectors, Monitor and Flag, detection, Quarantine and Block; EM1–EM5 with mocks | done (mocked) | `mailguard/` app (flag `mailguard`). Monitor by default; Flag, Quarantine and Block need separate write consent. Detection runs on features only; AI sees signal codes, never the body, and can only raise a verdict. No message body is stored. Gmail provider by Codex CLI. Google mailboxes must be on the workspace's verified domains (shared service account). Real Microsoft and Google tenants are untested: needs the app registrations and a test tenant. |
| 6 | F2 secondaries: report-phish, lookalike, breach, simulation; EM6–EM9 | done (mocked) | Report-phish in `mailguard` (forward to the workspace's report address; a mail relay posts it to `/hooks/report-phish/` with `MAILGUARD_INBOUND_SECRET`). Lookalike watch in `brandwatch/` (daily DNS and MX checks, crt.sh optional via `BRANDWATCH_CT_ENABLED`; results feed email scoring). Breach alerts in `breaches/` and simulations in `awareness/`, both by Codex CLI. Breach provider is open (D9): mock only. Simulations need the sending domain allowlisted in M365 or Google before real use. |
| 7 | F1b pentest: RoE, mock engine, sandbox and egress control, kill switch; PT1–PT4 with the mock engine | done (mock engine) | Built by Codex CLI, verified here. Signed, immutable rules of engagement on verified domains only; IPs pinned at start; private or unpinned addresses refused and logged; kill switch for the owner and customer service. Results stay unconfirmed until reviewed. A real engine waits on D3. |

## Log

- 2026-12-16: tracker created.
- 2026-12-16: Phase 1 done. Found and fixed an older bug: live scans never read the certificate (http.client drops the socket on "Connection: close"), so certificate expiry was always "unknown".
- 2026-12-16: Phase 2 done by Codex CLI (`codex exec`), reviewed and tested here. Full suite: 333 tests OK.
- Local machine note: Python on this Windows machine lacks some CA roots (example.com shows untrusted); the Docker image is not affected.
- 2026-12-16: Phase 3 by Codex CLI and Phase 4 here; ratings wired to moderation. Full suite: 358 tests OK.
- AI requests may now have no workspace (core migration 0003) so platform purposes like moderation are logged.
- 2026-12-16: Phase 5 (email core) and Phase 7 (mock pentest, Codex CLI). Full suite: 410 tests OK.
- 2026-12-16: Phase 6. Full suite: 443 tests OK. New pages are behind flags that are off locally, so they were checked through tests, not in the browser.
