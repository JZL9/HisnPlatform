# Phase 0 — Foundations

Status: **DRAFT — waiting for product-owner approval. No code is written until approved.**
Spec: [`master-prompt.md`](../master-prompt.md) §4, §5, §6 F4, §8, §10 row 0. Context: [`00-gap-analysis.md`](00-gap-analysis.md).

## 1. Goal and exit criteria

Lay the ground every later phase needs, with no customer-visible change except a tighter Django admin.

**Exit (from §10):** all 136 existing tests still pass (SQLite locally and PostgreSQL in CI); **ST1** and **ST4** pass; every Phase-0 AC below has a test.

## 2. Scope

| In | Out (later phase) |
| --- | --- |
| AI gateway refactor (`purpose`, schema validation, fallback, tenant-scoped cache, per-org budget hook) | Any new AI purpose's prompt (Phase 1+) |
| `User.account_type` + migration | Sign-up chooser and routing UI (0.5) |
| `staff` app: profiles, groups, levels, TOTP 2FA, audit, invitations (backend + plain accept pages), queue component, platform settings, `/staff/` skeleton | Styled staff pages, invitation UI polish, `/styleguide/` (0.5); real queues (2–4) |
| Plan-gating hooks for every 2.0 feature | Locked-feature UI hints (0.5, UX5) |
| Feature flags | — |
| Django admin restricted to superusers | — |

## 3. Acceptance criteria covered

Spec ACs: **ST1**, **ST4**. Phase-0 foundation ACs (new IDs, prefix `F0`, to be added to `user-stories.md` at phase end):

| ID | Acceptance criterion |
| --- | --- |
| ST1 | A staff invitation fixes group + level; the invitee sets a password, must enrol TOTP before any `/staff/` page except 2FA setup; after enrolment they see only their groups' queues; other groups' queue URLs return 403. |
| ST4 | A Team Lead can assign/reassign items only within a group where they are lead, only to members of that group; an Agent can claim an unassigned item in their group and cannot assign to others; every assignment writes a `StaffAuditEvent`. |
| F0-AI1 | `core.ai.explain()` keeps its behaviour: all existing AI tests pass unchanged. |
| F0-AI2 | Every gateway call names a registered `purpose`; an unknown purpose raises. |
| F0-AI3 | Provider output that fails the purpose's JSON schema (missing key, wrong enum) is rejected, logged as `bad_response`, and the purpose's fallback is returned. |
| F0-AI4 | For a tenant-scoped purpose, org A's cached response is never returned to org B. |
| F0-AI5 | When the per-org monthly budget (if set) or the global cap is exhausted, the call does not reach the provider and returns the fallback with `source="fallback"` and a reason. |
| F0-AT1 | Existing users migrate to `account_type="company"`; `account_type` cannot be set or changed by any public form or query/POST parameter (test posts `account_type=staff` to sign-up and profile). |
| F0-AT2 | `account_type="staff"` is set only by `staff.services.accept_invitation`; `account_type=staff` never implies `is_staff=True`. |
| F0-SA1 | Staff sessions expire after 30 min idle / 8 h absolute; customer sessions unchanged. |
| F0-SA2 | Every staff state change writes a `StaffAuditEvent` (who, action, target, before, after, reason, IP); the model refuses update and delete. |
| F0-SA3 | Viewing customer data through a queue item writes a `staff.view_customer_data` audit event; staff with no queue item for that org get 403. |
| F0-SA4 | A customer account (any org role) gets 403/redirect on every `/staff/` URL; a staff account without a membership gets 403 on every `/app/` URL (no org role is granted by a staff group and vice versa). |
| F0-SA5 | A deactivated staff user is logged out on next request and cannot sign in to `/staff/`. |
| F0-QU1 | Queue list shows only items of groups the user belongs to, oldest first; filters by status/assignee; SLA breach flag when `due_at < now`. |
| F0-PS1 | Only Platform Admins can change `PlatformSetting`s; values are validated (commission 0–50 %, refund threshold ≥ 0, timers ≥ 1); each change is audited with before/after. |
| F0-PG1 | `has_feature()` returns the §8 table for free/essential/business (table-driven test); demo orgs get business. |
| F0-PG2 | A view decorated with `feature_required("x")` returns 403 (HTMX: inline partial) for a plan without `x`, and runs for a plan with it. |
| F0-FF1 | A view behind a disabled flag returns 404; enabling the flag via setting makes it reachable. |
| F0-ADM1 | Django admin rejects a user with `is_staff=True` and `is_superuser=False`; superusers still get in. |

## 4. Design

### 4.1 AI gateway (`core/`)

Keep `core/ai.py` as the **public facade** (tests patch `core.ai.requests.post` and call `ai._reserve`, `ai.reservation_usd`, `ai.actual_usd`, `ai.budget`; they must keep working). Add:

- `core/ai_gateway.py`
  - `Purpose` dataclass: `code`, `schema` (dict: required keys, types, enums, max lengths), `system_prompt`, `fallback(payload) -> dict`, `tenant_scoped: bool = True`, `max_output_tokens`, `requires_opt_in: bool = True`.
  - `PURPOSES` registry + `register_purpose()`. Phase 0 registers only `finding_explain` (`tenant_scoped=False`, same prompt/schema as today). Names `scan_report`, `email_triage`, `moderation`, `pentest_dedupe` are reserved constants, registered in their phases.
  - `call(purpose_code, *, organization, user, payload, language) -> dict` with `source` ∈ `live|cache|fallback` and `fallback_reason`.
  - `validate(schema, data)` — small in-house validator (no new dependency): required keys, type, enum, `max_items`, `max_length`, plus a `cites` hook for Phase 1's observation-ID check.
  - Provider adapter protocol `complete(system, user_json, max_tokens) -> (content_dict, usage)`; `DeepSeekProvider` moved out of `explain()` (still uses the module-level `requests` imported in `core/ai.py`, so existing patches hold).
- `core/ai.py`: `explain()` becomes a thin call to the gateway with purpose `finding_explain`, keeping its current exceptions (`AIUnavailable` codes) for `findings/views.explain`.
- Budget: keep global `AIBudget` reserve/settle. Add nullable `Organization.ai_monthly_budget_usd` (Decimal, null = no org limit) and compute org spend from `AIRequest` this month. (D2 default: unset.)
- `AIRequest`: add `purpose` (CharField, default `finding_explain`) and index `(purpose, cache_key)`. Cache lookup = `purpose + cache_key` (+ `organization` when `tenant_scoped`).

### 4.2 Account type (`accounts/`)

- `User.account_type = CharField(choices=company|consultant|staff, default="company", db_index=True)`.
- Not in any `ModelForm.fields` (`SignUpForm`, `ProfileForm`) — explicit test that posting it is ignored.
- Helpers: `user.is_company`, `user.is_consultant`, `user.is_platform_staff` properties.
- Restrict `admin.site`: `config/admin.py` `SuperuserAdminSite` (or `admin.site.has_permission` override) → `is_active and is_superuser`.

### 4.3 `staff` app (new)

**Models**

| Model | Fields | Notes |
| --- | --- | --- |
| `StaffGroup` constants | `platform_admin`, `consultant_verification`, `customer_service`, `moderation` | Created as Django `Group`s by data migration with custom permissions (`staff.work_<group>`, `staff.lead_<group>`, `staff.manage_staff`, `staff.change_settings`, `staff.view_audit`). |
| `StaffProfile` | `user` 1:1, `display_name`, `invited_by` FK, `activated_at`, `deactivated_at`, `deactivated_reason`, `last_2fa_at` | Exists for every `account_type=staff` user. |
| `StaffMembership` | `profile` FK, `group` FK(`auth.Group`), `level` (`lead`/`agent`), `created_by`, `created_at`; unique (`profile`,`group`) | Source of truth for level. A service keeps `user.groups` in sync (test). Platform admin = membership in `platform_admin` (level ignored). |
| `StaffInvitation` | `email`, `group` FK, `level`, `token` (64, unique, `secrets.token_urlsafe`), `invited_by`, `expires_at` (72 h), `accepted_at`, `revoked_at`, `accepted_user` FK | Mirrors `organizations.Invitation`. Unique open invitation per email. Token compared with `secrets.compare_digest` via lookup on a SHA-256 of the token (store hash, not token). |
| `TOTPDevice` | (from library — see A-0-1) `user`, secret (encrypted with `integrations/crypto.py`), `confirmed`, `last_counter` (replay guard) | |
| `RecoveryCode` | `user`, `code_hash`, `used_at` | 10 codes, shown once. |
| `StaffAuditEvent` | `actor` FK (PROTECT), `action`, `target_type`, `target_id`, `organization` FK null, `before` JSON, `after` JSON, `reason` (500), `ip` (GenericIPAddress), `created_at` | `save()` refuses update; `delete()` raises; no admin change/delete permissions. Uses `organizations.tenancy.scrub` on JSON. |
| `QueueItem` | `queue` (group code), `kind` (registered string), `content_type` + `object_id` (GenericFK, nullable), `organization` FK null, `title`, `status` (`open`/`claimed`/`waiting`/`done`), `assignee` FK null, `priority` (0–3), `due_at`, `created_at`, `closed_at`, `outcome` | Index (`queue`,`status`,`created_at`). `kind` registry in `staff/queues.py` (phase-specific kinds register later; tests register a fake kind). |
| `QueueNote` | `item` FK, `author` FK, `body` (2000), `created_at` | Staff-only notes. |
| `PlatformSetting` | `key` (unique, choices), `value` JSON, `updated_by`, `updated_at` | Typed accessors in `staff/settings_registry.py`: `commission_percent=15` (D4), `refund_admin_threshold_sar=1000`, `stuck_consultant_reply_hours=48`, `stuck_company_confirm_days=7` (D6). Defaults live in code; a row exists only once changed. |

**Services** (`staff/services.py`, `staff/permissions.py`)

- `invite_staff(actor, email, group, level)`, `revoke_invitation`, `accept_invitation(token, password) -> user` (creates/updates `User` with `account_type=staff`, `StaffProfile`, `StaffMembership`), `deactivate_staff(actor, profile, reason)`, `set_membership(actor, profile, group, level)`, `set_setting(actor, key, value, reason)`.
- `permissions`: `is_platform_admin(user)`, `groups_for(user)`, `is_lead(user, group)`, `can_view_queue`, `can_assign(actor, item, assignee)` (lead of item's group **and** assignee is member of that group; platform admin can always), `can_claim(actor, item)`.
- `queue.claim(actor, item)`, `queue.assign(actor, item, assignee, reason)`, `queue.add_note`, `queue.close(actor, item, outcome, reason)` — all `select_for_update`, all audited.
- `audit_staff(actor, action, target, before=None, after=None, reason="", organization=None, request=None)`.
- `grant_customer_view(actor, item)` → returns org only if actor can see the item; writes `staff.view_customer_data` (F0-SA3).

**Middleware & decorators**

- `staff.middleware.StaffSecurityMiddleware` (after `AuthenticationMiddleware`, before `WorkspaceMiddleware`): for `account_type=staff` → idle/absolute expiry (F0-SA1) via session timestamps; deactivated → logout (F0-SA5); sets `request.staff_2fa_ok` from session flag set at TOTP verify.
- `WorkspaceMiddleware`: unchanged logic; staff have no membership, so `/app/` views redirect → change `workspace_required` to return 403 (not "create workspace") for non-company accounts (F0-SA4). Consultants get the same 403 until Phase 2.
- `staff_required(groups=None, level=None, platform_admin=False)` decorator: login + `account_type=staff` + active + `staff_2fa_ok` (else redirect to `/staff/2fa/`).

**URLs** (`/staff/`, `staff/urls.py`, `app_name="staff"`)

| URL | View | Access |
| --- | --- | --- |
| `/staff/` | `dashboard` — counts per visible queue, SLA breaches, oldest item | staff + 2FA |
| `/staff/2fa/setup/` | `totp_setup` — QR + secret + confirm code → recovery codes | staff, signed in, not yet enrolled |
| `/staff/2fa/verify/` | `totp_verify` — code or recovery code; axes-style rate limit (5 / 15 min) | staff, enrolled |
| `/staff/join/<token>/` | `accept_invitation` — set password (+ name) → sign in → 2FA setup | anonymous; token valid |
| `/staff/queues/<queue>/` | `queue_list` (HTMX filters) | member of that group |
| `/staff/queues/<queue>/<pk>/` | `queue_item` (notes, history) | member |
| `/staff/queues/<queue>/<pk>/claim/` | POST | agent/lead of group |
| `/staff/queues/<queue>/<pk>/assign/` | POST | lead of group / platform admin |
| `/staff/queues/<queue>/<pk>/note/` | POST | member |
| `/staff/admin/staff/` | list, invite, change membership, deactivate | platform admin |
| `/staff/admin/settings/` | `PlatformSetting` edit with reason | platform admin |
| `/staff/admin/audit/` | `StaffAuditEvent` list, filters, paginated | platform admin |

**Templates** (`templates/staff/`): `base_staff.html` (extends `app_base.html` with a staff nav: their queues · Dashboard · Admin items), `dashboard.html`, `queue_list.html`, `_queue_rows.html`, `queue_item.html`, `2fa_setup.html`, `2fa_verify.html`, `accept.html`, `admin_staff.html`, `admin_settings.html`, `audit.html`. Functional Bootstrap only; Phase 0.5 restyles them with tokens.

**Jobs** (`staff/jobs.py`, registered in `core.jobs`): `staff_expire_invitations` (daily, marks expired; idempotent). `scheduler.schedule_due` gains a call. SLA breach is computed on read in Phase 0 (no notifications yet).

**Management command:** `create_platform_admin --email` → creates a `platform_admin` invitation and prints the accept URL once (Q6 default). Refuses if `HISN_ENV=production` and an active platform admin exists unless `--force`.

### 4.4 Plan gating (`billing/entitlements.py`)

Add keys to `FEATURES` per §8 / D8: `scan_ai_report` (all), `pentest_addon` (business, add-on flag later), `mail_monitor`, `mail_flag` (essential, business), `mail_quarantine`, `mail_block` (business), `awareness` (business), `lookalike`, `report_phish` (essential, business), `breach` (business), `marketplace_tickets` (all). Free keeps `max_domains=1`.

- `billing/decorators.py`: `feature_required(feature)` (after `workspace_required`); 403 page or HTMX partial `partials/_locked.html` (plain in Phase 0, designed in 0.5).
- Template tag `{% has_feature "x" as allowed %}` in `core/templatetags/hisn.py`.

### 4.5 Feature flags (`core/flags.py`)

- `FLAGS = {"landing_v2": False, "staff_console": True, "marketplace": False, "scan_ai": False, "mailguard": False, "awareness": False, "brandwatch": False, "pentest": False, "moderation": False}`; overrides from env `HISN_FLAGS_ON` / `HISN_FLAGS_OFF` (comma lists) read in settings.
- `flag_enabled(name)`, decorator `flag_required(name)` → 404 when off, template tag `{% flag "x" as on %}`. Unknown flag name raises (typo guard).
- DB-editable flags are deliberately not built (simpler, safer; deploy-time change).

## 5. Migrations

| App | Migration | Kind | Reversible |
| --- | --- | --- | --- |
| `accounts` | `00xx_user_account_type` | AddField with default `company` (no data step needed) | yes |
| `organizations` | `00xx_organization_ai_monthly_budget` | AddField nullable | yes |
| `core` | `00xx_airequest_purpose` | AddField default `finding_explain` + index | yes |
| `staff` | `0001_initial` | all staff models | yes |
| `staff` | `0002_groups_and_permissions` | data: create 4 `Group`s + custom permissions | yes (reverse deletes them) |
| `staff` (if TOTP is in-house) | included in `0001` | — | — |

One app owns each migration (§12 rule 3). `makemigrations --check` stays clean in CI.

## 6. Tests (mapped to ACs)

Pyramid: most tests are unit/service tests; views use Django `TestCase` + client; no E2E in Phase 0. All providers mocked; no network.

| File | Tests | ACs |
| --- | --- | --- |
| `core/tests.py` (existing AI tests untouched) + `core/tests_ai_gateway.py` | unknown purpose raises; schema reject → fallback + `bad_response`; tenant cache isolation (two orgs, same payload, provider called twice); global cap and org cap → no provider call; `finding_explain` cache still global | F0-AI1–5 |
| `accounts/tests.py` | migration default; signup/profile POST with `account_type=staff` ignored; `is_staff` independence | F0-AT1, F0-AT2 |
| `config` / `core/tests.py` | admin: `is_staff` non-superuser denied, superuser allowed | F0-ADM1 |
| `staff/tests/test_invitations.py` | invite → accept → `account_type=staff`, membership with fixed group/level; token reuse/expiry/revoke refused; hash stored, not token; anonymous POST cannot pick group/level | ST1, F0-AT2 |
| `staff/tests/test_2fa.py` | every `/staff/` URL redirects to setup before enrolment; valid TOTP (frozen time) passes; replayed code refused; recovery code works once; rate limit after 5 failures | ST1 |
| `staff/tests/test_permissions.py` | table-driven: for each group × level × URL → expected status; customer→staff URLs 403; staff→`/app/` 403 | ST1, F0-SA4 |
| `staff/tests/test_queue.py` | list scope by group, oldest first, SLA flag; lead assigns within group ✓, to non-member ✗, in other group ✗; agent claim ✓, agent assign ✗; concurrent claim (second gets conflict) | ST4, F0-QU1 |
| `staff/tests/test_audit.py` | every service writes one event with before/after; update/delete raise; customer-data view audited | F0-SA2, F0-SA3 |
| `staff/tests/test_sessions.py` | idle and absolute expiry for staff only; deactivated user logged out | F0-SA1, F0-SA5 |
| `staff/tests/test_settings.py` | admin-only, validation bounds, audit before/after, defaults when no row | F0-PS1 |
| `billing/tests.py` | §8 matrix table test; `feature_required` 403 / HTMX partial / allowed | F0-PG1, F0-PG2 |
| `core/tests.py` | flag off → 404, on → 200, unknown flag raises | F0-FF1 |

Target: +~60 tests; all 136 existing tests unchanged and green.

## 7. Rollout

1. Merge behind flags: `staff_console` on (nothing links to it for customers); everything else off.
2. Deploy runs migrations (all additive). No customer-visible change except admin restriction → **tell superusers first** (any non-superuser `is_staff` account loses admin access; list them before deploy with a one-off query).
3. Run `create_platform_admin` once per environment; first admin enrols TOTP; invites the team.
4. Readiness: add rows "Staff console, roles, 2FA, audit" (`fixture-tested`), "AI gateway" (`fixture-tested`; DeepSeek live stays `blocked`).
5. Rollback: flags off; migrations are reversible; `core/ai.py` facade means `findings` views are unaffected.

## 8. Implementation order (small reviewable steps)

1. Feature flags + plan-gating keys/decorator (no models; low risk).
2. `account_type` + admin restriction.
3. AI gateway behind the facade (existing tests as the safety net first, then new ones).
4. `staff` models + migrations + audit.
5. Invitations + 2FA + middleware.
6. Queue component + permissions + console views.
7. Platform settings + admin pages + management command.
8. Docs (`user-stories.md`, `uml.md`, `readiness.md`, README) + quality passes.

Each step: failing tests first (from §6), implement, full suite green.

## 9. Quality passes (§12 rule 6)

`engineering:code-review` on each step's diff; `/security-review` (substitute for the missing OWASP plugin) with an ASVS L2 checklist focus: V2 authentication (TOTP, recovery codes, invitation tokens), V3 sessions, V4 access control, V7 logging; security-guidance plugin warnings resolved; spec-driven-dev `sdd-plan-reviewer` + `sdd-plan-standards` on this plan after approval, `sdd-final-reviewer` at the end. Python Pro Review is missing → covered by code-review.

## 10. Assumptions (§12 rule 4)

- **A-0-1 (TOTP) — decided after research** ([report](reports/HISN%20open%20decisions%20research.md)): use `django-otp>=1.8.1` (`django_otp` + `django_otp.plugins.otp_totp`; its CI matrix covers Django 6.1 on Python 3.14). Two fixes for OWASP ASVS 5.0 V6: (a) the TOTP key is stored **encrypted** — `staff.StaffTOTPDevice` subclasses django-otp's `TOTPDevice` pattern with the key kept AES-256-GCM-encrypted via `integrations/crypto.py` and decrypted only in `bin_key`; (b) recovery codes are HISN's own `RecoveryCode` model (salted hash, single use), **not** `otp_static` (which stores plaintext). Settings: `OTP_TOTP_TOLERANCE=1`, `OTP_ADMIN_HIDE_SENSITIVE_DATA=True`, replay guard via django-otp's `last_t`. Axes stays on the password step; failed OTP attempts use django-otp's built-in throttling plus a 5-per-15-min cache limit. QR rendered as inline SVG with `segno` (pure Python, BSD). Rejected: django-two-factor-auth (no Django 6.x release), `allauth.mfa` (takes over the login flow; replay check needs a shared cache).
- **A-0-2:** Staff and customers share one `User` table and one sign-in page (§7.3); separation is by `account_type`, middleware and decorators, not separate auth backends.
- **A-0-3:** Staff session limits 30 min idle / 8 h absolute (spec says "shorter"; numbers are mine).
- **A-0-4:** Invitation tokens expire after 72 h; only a SHA-256 hash is stored.
- **A-0-5:** `workspace_required` returns 403 for non-company accounts instead of redirecting to "create workspace" (a staff or consultant must not create a workspace by accident).
- **A-0-6:** One `account_type` per user (Q3 default).
- **A-0-7:** Feature flags are env-driven, not DB-editable.
- **A-0-8:** Gateway schema validation is in-house (no `jsonschema` dependency) since schemas are small and fixed.
- **A-0-9:** Platform settings defaults live in code; D4/D6 values used.

## 11. Known risks for this phase

R1 (TOTP lib on Django 6.1), R7 (uncommitted tree), R8 (routing/admin change), R9 (two role systems) — see gap analysis §4.
