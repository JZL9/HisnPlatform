# Readiness checklist

Status values: `unconfirmed`, `sandbox-verified`, `live-verified`, `blocked`.

| Dependency | Needed for | Status | Owner | Notes |
| --- | --- | --- | --- | --- |
| Hosting (Linux VPS) | Live pilot | unconfirmed | A | Persistent jobs, TLS, backups |
| Domain and DNS access | Live pilot, callbacks | unconfirmed | A | |
| SMTP provider | Password reset, alerts | unconfirmed | A | Mailpit locally |
| Microsoft 365 app registration and admin consent | Workflow 2 | unconfirmed | A | Read-only secure scores |
| Cloudflare zone-scoped read token | Workflow 2 | unconfirmed | A | |
| Telegram bot | Business alerts | unconfirmed | A | Opt-in only |
| Moyasar merchant activation | Paid plans | unconfirmed | B | Live billing pending verification |
| Moyasar subscriptions enablement and plan IDs | Paid plans | unconfirmed | B | Test and live separately |
| DeepSeek prepaid key | Optional explanations | unconfirmed | B | USD 5 hard ceiling |
| CDN or cloud storage | Large public assets | unconfirmed | B | Local fallback in development |
| Privacy, billing and tax review | Real data or payments | unconfirmed | Both | Qualified reviewer required |
