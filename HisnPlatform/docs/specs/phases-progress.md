# HISN 2.0 phases 1–7: progress

Source of truth: `docs/master-prompt.md` §6 (features) and §10 (phase plan). Work goes in phase order.
Rules while this runs: no push until the product owner says so; commits are allowed locally,
authored by the user with no AI attribution; never commit `.env`, `.env.*` or agent folders.

Status values: todo, in progress, done, blocked (with the reason).

| Phase | Scope | Status | Evidence / notes |
| --- | --- | --- | --- |
| 1 | F1 scan: new passive checks (TLS versions, headers incl. CSP/Permissions-Policy, cookies, exposure paths, tech banners, mixed content, security.txt, MTA-STS), AI scan report with cited observations and fallback; SC1–SC4 | done | `domains/checks/surface_checks.py`, `domains/report.py`, `ScanReport` (migration 0005); tests `domains/test_surface_checks.py`, `domains/test_scan_report.py`; checked in the demo workspace |
| 2 | F3 marketplace without money: consultant profiles, verification queue, directory, tickets with dual close, stuck rules; CN1, CN2, TK2, TK4, ST2 | done | Built by Codex CLI, verified here: `consultants/`, new `tickets/` app, behind flag `marketplace` (off). Tests pass. Not yet clicked through in the browser (flag is off in local .env). Deploy must schedule `manage.py escalate_stuck_tickets`. |
| 3 | F3 payments: quotes, Moyasar payment, commission, mocked payouts, CS outcomes; TK1, TK3, ST3 | todo | Payouts stay blocked until D5 is answered |
| 4 | F4b moderation: queue, AI pre-screen, appeals; MD1, MD2 | todo | |
| 5 | F2 email core: M365 then Google connectors, Monitor and Flag, detection, Quarantine and Block; EM1–EM5 with mocks | todo | Real tenants stay blocked until tested |
| 6 | F2 secondaries: report-phish, lookalike, breach, simulation; EM6–EM9 | todo | |
| 7 | F1b pentest: RoE, mock engine, sandbox and egress control, kill switch; PT1–PT4 with the mock engine | todo | No real engine (D3 open) |

## Log

- 2026-12-16: tracker created.
- 2026-12-16: Phase 1 done. Found and fixed an older bug: live scans never read the certificate (http.client drops the socket on "Connection: close"), so certificate expiry was always "unknown".
- 2026-12-16: Phase 2 done by Codex CLI (`codex exec`), reviewed and tested here. Full suite: 333 tests OK.
- Local machine note: Python on this Windows machine lacks some CA roots (example.com shows untrusted); the Docker image is not affected.
