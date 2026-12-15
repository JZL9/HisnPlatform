# Phase 0.5 — Experience foundation

Status: **DRAFT — waiting for product-owner approval. Starts only after Phase 0 is done.**
Spec: [`master-prompt.md`](../master-prompt.md) §7 (all), §10 row 0.5. Context: [`00-gap-analysis.md`](00-gap-analysis.md), depends on [`phase-0.md`](phase-0.md).

## 1. Goal and exit criteria

A calm, fast, Arabic-first front door and the right home for each account type.

**Exit (from §10):** **UX1–UX6** pass; screenshots at 360/768/1440 px × AR/EN × light/dark attached to the phase report; Lighthouse mobile scores for `/` recorded in `readiness.md`; all earlier tests green.

## 2. Scope

| In | Out |
| --- | --- |
| Design tokens in `static/css/hisn.css`, component partials, staff-only `/styleguide/` | New CSS framework (forbidden by §7.1 rule 6) |
| Landing page `/` per §7.2 (behind flag `landing_v2`), pricing section + compare table from the plan catalog | Monthly/yearly switch (hidden, D10) |
| Sign-up chooser; 3-field company sign-up; consultant account step | Consultant profile wizard body (Phase 2) — this phase ends on a placeholder "Complete your profile" page |
| Staff invitation flow: console invite UI, styled accept page, mandatory 2FA (backend from Phase 0) | — |
| One sign-in page; routing by `account_type`; three app shells (≤ 6 nav items each) | Content of shell items that belong to later phases (shown as locked or "coming soon" behind flags) |
| Locked-feature hints (UX5) | Upgrade checkout changes (existing Moyasar flow reused) |
| Self-hosted IBM Plex Sans Arabic | Teaser scan of unverified domains (D7: off) |

## 3. Acceptance criteria and tests

| ID | Acceptance criterion (from §7.5) | Tests |
| --- | --- | --- |
| UX1 | Headline ≤ 10 words in AR and EN; one primary button above the fold at 360 px; plan cards come from the catalog; the compare table opens without reload. | `core/tests_landing.py`: render `/` in `ar` and `en`, parse the `h1` text → word count ≤ 10; exactly one `.btn-primary` inside `[data-hero]`; prices in HTML equal `billing.plans.PLANS` values (change a plan in the test via `override` → page changes); compare table present in DOM and toggled by a `<details>`/`aria-expanded` button (no request). Browser check at 360 px recorded as screenshot (manual evidence for "above the fold"). |
| UX2 | The hero domain field carries the domain through sign-up into domain verification. | GET `/?` form → `accounts:signup?domain=example.sa`; value stored in session (`pending_domain`) after validation (`Domain` name normaliser reused); after company sign-up + workspace creation, `/app/domains/add/` is prefilled; invalid / private / IP values dropped silently. |
| UX3 | The chooser shows two paths; the company form has 3 fields; posting `account_type=staff` or any role field is ignored or refused. | Chooser renders two links; company form has exactly fields `email`, `password`, `company_name` (+ hidden `plan`, `domain`); POST with `account_type=staff`, `is_staff=1`, `is_superuser=1`, `role=owner`, `group=platform_admin` → user is `company`, not staff/superuser, membership role Owner of their own new org only; consultant POST → `account_type=consultant`, no `Membership`; `?plan=business` preselects; unknown plan → free. |
| UX4 | Company, consultant and staff each reach their own home; staff without 2FA are sent to 2FA setup. | One test per type through the real login view: company → `/app/`, consultant → `/consultant/`, staff enrolled → `/staff/2fa/verify/` → `/staff/`, staff not enrolled → `/staff/2fa/setup/`; `?next=` honoured only if it is inside the account's own area (staff cannot be sent to `/app/…`, company cannot be sent to `/staff/…`); open-redirect `next=https://evil` ignored. |
| UX5 | Locked items show an inline hint; no modal; direct URL access is refused on the server. | Free org: nav item for a gated feature has the lock hint and `Upgrade` link (template test); no `modal` markup on the page; direct GET to a gated view → 403 page with the same hint (uses Phase 0 `feature_required`). |
| UX6 | Screenshots at 360/768/1440 × AR/EN × light/dark attached; Lighthouse scores recorded. | Manual evidence via the built-in browser preview: 12 screenshots per key page (`/`, sign-up chooser, company sign-up, consultant sign-up, sign-in, `/app/`, `/consultant/`, `/staff/`, `/styleguide/`); Lighthouse mobile for `/` (Performance and Accessibility ≥ 90, LCP < 2.5 s) recorded in `readiness.md`. |

Additional phase ACs (`F05` prefix):

| ID | Acceptance criterion | Test |
| --- | --- | --- |
| F05-1 | `/styleguide/` is visible only to staff (any group) with 2FA; others get 404 (not 403, to avoid advertising it). | view test per account type |
| F05-2 | A Platform Admin invites staff from `/staff/admin/staff/` choosing group + level; a Team Lead or Agent cannot reach the invite form. | permission tests |
| F05-3 | Every new user-facing string exists in Arabic (`compilemessages` + a test that no new msgid in `locale/ar` is empty or fuzzy). | i18n test |
| F05-4 | Every form field has a `<label>`, `<html lang dir>` matches the language, focus style is visible (CSS token test: `:focus-visible` rule exists). | template tests + manual keyboard pass |
| F05-5 | Public forms (sign-up, hero domain, sign-in) are rate limited (sign-up: 10/hour/IP) and CSRF protected. | tests with the cache-backed limiter |

## 4. Design

### 4.1 Design system (`static/css/hisn.css`, `templates/partials/`)

- **Tokens** (CSS custom properties, light + dark): colors (existing emerald, emerald-strong, sand, sand-soft, charcoal, focus + semantic `--hisn-success/warning/danger/info` checked for WCAG AA contrast in both themes), spacing `--space-1..8` (4/8 px scale), type scale (`--text-xs..3xl`, line-heights; no `letter-spacing` under `:lang(ar)`), radii (`--radius-sm/md/lg/pill`), shadows (`--shadow-1/2`), motion (`--ease-out`, `--dur-fast 150ms`, `--dur-base 200ms`, `--dur-slow 250ms`) with `@media (prefers-reduced-motion: reduce)` zeroing durations.
- Map tokens onto Bootstrap 5.3 variables (`--bs-*`) so existing pages improve without template edits.
- **Font:** self-host IBM Plex Sans Arabic WOFF2 (400/500/600/700, Arabic + Latin subsets) under `static/fonts/`, `font-display: swap`, preload the 400 weight; remove the Google Fonts links from `base.html` (C7).
- **Partials** (new or reworked): `_button.html`, `_card.html`, `_stat.html` (number + label), `_badge.html`, `_locked.html` (lock icon + one-line benefit + `Upgrade` link), `_empty_state.html` (one sentence + one button), `_skeleton.html`, `_choice_card.html` (sign-up chooser), `_plan_card.html` (reworked), `_compare_table.html`, `_steps.html` (wizard progress), `_queue_table.html` (staff).
- **Icons:** inline SVG sprite `static/img/icons.svg` (lock, check, shield, mail, user-check, wrench, arrow); arrows flip in RTL with `[dir=rtl] .icon-dir { transform: scaleX(-1) }`.
- **Motion:** HTMX swaps get `htmx-swapping/settling` fades; View Transitions via `@view-transition { navigation: auto; }` where supported; skeleton shown when a request takes > 300 ms (`hisn.js` timer on `htmx:beforeRequest`).
- **`/styleguide/`** (`core` view, `staff_required` + 404 for others): every token and partial rendered in AR/EN, light/dark.

### 4.2 Landing page `/` (`core/views.home`, `templates/core/landing.html`)

Behind flag `landing_v2` (old `home.html` stays as fallback until the flag flips). Sections exactly per §7.2:

1. Nav: logo · Features · Pricing · Consultants (anchor; hidden until ≥ 3 approved consultants exist, i.e. hidden in this phase) · AR/EN · theme · `Sign in` · **`Start free`**.
2. Hero: headline AR «اعرف ثغراتك، وأغلقها بثقة.» / EN "Find your security gaps. Close them with confidence."; one subline ≤ 20 words; inline form `domain` + **"Scan my site"** → `GET /accounts/signup/?domain=…&path=company`; quiet "See the demo" link (only if `DEMO_MODE_ENABLED`); CSS-only animated product card (score → top findings → "Fixed ✓"), static under reduced motion; trust row "No card needed · Arabic first · Read-only by default".
3. Four pillars (icon + 2–3 word title + one line).
4. How it works (3 steps).
5. Pricing: three cards from `billing.plans.PLANS`; middle (`essential`) marked "Most popular" via `is_featured`; each: name, price, `best_for`, ≤ 5 checkmarks, one button (`Start free` → signup company; paid → `signup?plan=<code>&path=company`). "Compare all features" = `<button aria-expanded>` that reveals the server-rendered table in place (no request). Yearly switch rendered only if any plan has `yearly_amount_halalas` (none → hidden, D10). Band: "Are you a cybersecurity consultant? **Join as an expert →**" → `signup?path=consultant`.
6. Verified consultants: rendered only when ≥ 3 approved profiles exist → hidden in this phase (no fake people).
7. FAQ ≤ 5 `<details>` items.
8. Final CTA + footer.

`/pricing/` keeps working and reuses the same pricing partial (UX1 prices from one source). `/how-it-works/` stays.

Plan catalog extension (`billing/plans.py`, per A-0.5-1): add `best_for`, `highlights` (≤ 5, enforced by a test), `is_featured`, `yearly_amount_halalas=None`, and `FEATURE_MATRIX` (rows → per-plan values) derived from `entitlements.FEATURES` so the compare table and gating cannot drift.

### 4.3 Sign-up and sign-in (`accounts/`)

| URL | View | Notes |
| --- | --- | --- |
| `/accounts/signup/` | `signup_choose` | Two `_choice_card`s: "For my company" / "I'm a consultant". Carries `plan` and `domain` query params. If `path=company|consultant` is given, renders that form directly. |
| `/accounts/signup/company/` | `signup_company` | `CompanySignUpForm`: `email`, `password` (one field, show/hide toggle, Django validators), `company_name`; hidden `plan` (validated against catalog, default `free`), `domain` (validated, stored in session). One transaction: `User(account_type=company, username=<from email>)` + `Organization(name, plan_code="free")` + `Membership(OWNER)` + `audit("workspace.created")`. Sends verification email. Paid plan → after email is verified, the overview shows a single "Finish upgrade" primary action that goes to the existing `billing:checkout` (server-side amount; Moyasar redirect) — "Start free, upgrade later" link always present. |
| `/accounts/signup/consultant/` | `signup_consultant` | `ConsultantSignUpForm`: `full_name`, `email`, `password`. Creates `User(account_type=consultant)`; no org. Redirects to `/consultant/` which shows a placeholder wizard step 1 + "Under review" explanation stub (Phase 2 fills it). |
| `/accounts/login/` | existing `LoginView` + `EmailOrUsernameBackend` + `LoginForm` labelled "Email" | One page for everyone. `accounts.routing.home_for(user)` used as success URL. Axes keeps locking on the submitted identifier + IP. |
| `/accounts/after-login/` | `route` | Resolves `home_for(user)` + safe `next` check (`url_has_allowed_host_and_scheme` + area prefix match). `LOGIN_REDIRECT_URL` points here. |

- **Staff never sign up publicly:** no public URL accepts group/level/account type; staff creation remains only `staff.services.accept_invitation` (Phase 0). Test UX3 posts every privileged field name to every public form.
- `organizations:create` remains for existing users adding a second workspace (company accounts only).

### 4.4 Staff invitation flow (UI on top of Phase 0)

- `/staff/admin/staff/` (Platform Admin): table of staff (groups, level, 2FA status, last sign-in), "Invite staff" (email, group, level, reason) → sends `templates/emails/staff_invitation.txt` (AR/EN) through `notifications.email`; revoke; change level; deactivate (confirm screen with reason, not a modal).
- `/staff/join/<token>/`: styled `auth_base` page: name + one password field → sign in → `/staff/2fa/setup/` (QR + manual key + confirm) → recovery codes page ("Save these codes", one primary action "I saved them") → `/staff/`.

### 4.5 Routing and app shells

- `accounts/routing.py`: `home_for(user)` → company `core:overview` (`/app/`), consultant `consultants:home` (`/consultant/`, a minimal `consultants` app shell is created in this phase with only `home` view + template; models come in Phase 2 — or a `core` view if the team prefers no empty app, see A-0.5-4), staff `staff:dashboard` (2FA gate applies).
- Shell templates: `app_base.html` gains `{% block nav %}` filled by `_nav_company.html` (Overview · Findings · Email protection · Experts · Reports · Settings), `_nav_consultant.html` (Tickets · Profile · Earnings · Reviews), `_nav_staff.html` (their queues · Dashboard · Admin: Staff, Settings, Audit). Max 6 items enforced by a template test. Items for features whose flag is off are omitted; items gated by plan show `_locked.html` inline (UX5). Plan badge in the sidebar footer.
- Company first screen: refactor `core/overview.html` to one score + "Your next 3 actions" (top 3 from existing `top_findings` + "Add a domain" / "Verify your email" when relevant); everything else behind "Details". Existing data and tests reused.
- Consultant first screen: "Open tickets that need a reply" empty state (one sentence + "Complete your profile").
- Staff first screen: their first queue, oldest item first (Phase 0 component).

## 5. Templates (new / changed)

New: `core/landing.html`, `core/styleguide.html`, `partials/_choice_card.html`, `_locked.html`, `_compare_table.html`, `_skeleton.html`, `_steps.html`, `_stat.html`, `_card.html`, `_button.html`, `_nav_company.html`, `_nav_consultant.html`, `_nav_staff.html`, `registration/signup_choose.html`, `registration/signup_company.html`, `registration/signup_consultant.html`, `consultants/home.html`, `staff/accept.html` (restyled), `staff/recovery_codes.html`, `emails/staff_invitation*.txt`.
Changed: `base.html` (fonts, View Transitions meta), `app_base.html` (nav block, plan badge position), `partials/_navbar.html` (landing nav), `partials/_plan_card.html`, `core/pricing.html`, `core/overview.html`, `registration/login.html`, `registration/signup.html` (redirects to chooser), `static/css/hisn.css`, `static/js/hisn.js` (password toggle, compare toggle, skeleton timer).

## 6. Models and migrations

No new tables except the optional `consultants` app shell (no models yet → no migration). `billing/plans.py` changes are code. Phase 0 already added `account_type` and staff tables. → **Zero migrations expected**; `makemigrations --check` must stay clean.

## 7. Jobs

None new. (Verification email and staff invitation email are sent inline today with the existing error handling; if the team prefers, enqueue them as `send_email` jobs — not required by any AC.)

## 8. Rollout

1. Ship with `landing_v2` **off**; sign-up chooser, routing and shells are on (they replace current sign-up/login; existing users route to `/app/` as before since they are `company`).
2. Demo path stays (`/demo/`); demo users are `company`.
3. Review the landing page on staging with the flag on (screenshots, Lighthouse), native-Arabic copy pass by the team, then flip `landing_v2` on.
4. Readiness rows: "Landing page and pricing" (`fixture-tested` + Lighthouse numbers), "Responsive layout" moves from `unfinished` to the checked state with screenshot evidence, "Sign-up chooser and routing" (`fixture-tested`), "Staff invitations" (`fixture-tested`; email delivery `blocked` until SMTP).
5. Rollback: flag off restores the old home page; routing falls back to `/app/` for all.

## 9. Implementation order

1. Tokens + self-hosted font + partials + `/styleguide/` (load **frontend-design** first).
2. Plan catalog extension + pricing partial + compare table.
3. Landing page behind flag.
4. Email-or-username backend, sign-up chooser, company and consultant forms, domain carry-over.
5. Routing + shells + locked hints.
6. Staff invitation UI + recovery codes page.
7. Screenshots (built-in browser, 3 widths × 2 languages × 2 themes), Lighthouse, keyboard pass, copy cut.
8. Docs + quality passes.

## 10. Quality passes

frontend-design before each page; after each page a self-critique against §7.1 (one primary action, text budget, no pop-ups) since the Design plugin's `design-critique` / `ux-copy` / `accessibility-review` are **not installed**; accessibility: template tests + manual keyboard/screen-reader-label pass, axe-core scan only if Q8 is approved or the Axe plugin is installed; `engineering:code-review` and `/security-review` on the diff (focus: open redirect in `next`, mass assignment on sign-up, rate limiting, session fixation on login). Landing Page Design plugin missing → §7.2 order used as the plan.

## 11. Assumptions

- **A-0.5-1:** Plans stay in `billing/plans.py` (extended), treated as the "Plan model" of §7.2 (C1, Q1).
- **A-0.5-2:** Keep the `username` column; new users get `username` derived from email; login accepts email or username (C6).
- **A-0.5-3:** One password field with show/hide (no confirm) to meet "3 fields only"; password reset covers typos.
- **A-0.5-4:** `/consultant/` is served by a new `consultants` app containing only a home view now (keeps URLs stable for Phase 2). Alternative: a `core` view moved later.
- **A-0.5-5:** A paid plan chosen at sign-up does not force checkout before the workspace exists; the user lands in the free workspace with one "Finish upgrade" action (spec: "goes to Moyasar checkout after email verification and workspace creation"; checkout keeps its existing server-side checks).
- **A-0.5-6:** Hero domain is stored only in the session, never in a cookie or URL after the first hop, and is not scanned until verified (D7 off).
- **A-0.5-7:** The "Consultants" nav anchor and section stay hidden until ≥ 3 approved consultants exist (none can exist before Phase 2).
- **A-0.5-8:** Copy in this plan is a first draft; native Arabic copy is written (not translated) by the team in step 7.

## 12. Implementation notes (December 2026)

What was built differs from the plan above in these places:

- **Company navigation.** Six primary items at most: Overview, Domains, Findings, Message review (becomes "Email protection" when the `mailguard` flag is on, locked on Free), Experts (only with the `marketplace` flag, "coming soon"), Reports. Connected services, Notifications, Team, Billing, Workspace settings, Activity log and My account sit in a second "Settings" group, so no page lost its link.
- **Consultant navigation.** Tickets and My account only. Profile, Earnings and Reviews arrive with Phase 2.
- **Staff shell.** The Phase 0 console layout (`staff/base_staff.html`) is kept as the staff shell; no separate `_nav_staff.html`.
- **Overview redesign** ("one score + your next 3 actions") is not done. The overview gained a single next-action card for a pending upgrade or the domain from the hero; the rest of the page is unchanged.
- **Paid plan at sign-up.** "Finish upgrade" goes to the Billing page, where the existing consent and checkout run. It does not jump straight to Moyasar.
- **Partials.** Added `_icon`, `_locked`, `_choice_card`, `_stat`, `_steps`, `_skeleton`, `_pricing` (cards and compare table), `_nav_company`, `_nav_consultant`. `_button`, `_card`, `_badge` were not needed on top of Bootstrap classes.
- **Translations.** `core/i18n_audit.py` reads templates with Django's lexer and Python with `ast`, so the Arabic check runs without `xgettext`. New Arabic strings were appended to `locale/ar/LC_MESSAGES/django.po` and compiled with polib. They are a first draft for the native copy pass (A-0.5-8).
- **Rate limits** use the same client-IP resolution as django-axes.
- **UX6 not done.** Screenshots and Lighthouse need a preview server on its own database with the `landing_v2` flag and an encryption key set. Running the existing `hisn-web` launch entry needs `migrate` on the local database first.
