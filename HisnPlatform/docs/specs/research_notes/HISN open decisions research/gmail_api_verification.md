# Gmail API access for an email-security SaaS (HISN): scopes, verification, CASA, DWD, push and quotas, phishing simulation, add-ons

Research date: 2026-12-15. Most Google pages fetched showed no "last updated" date (only a "(c)2026" footer), so the dates below are retrieval dates unless stated. Google changes these policies often: re-check before committing to a plan.

## 1. Which Gmail scopes map to Monitor / Flag / Quarantine / Block, and how are they classified?

### Takeaway
Every Gmail scope that can read message content or change message labels is **Restricted**: gmail.readonly, gmail.metadata, gmail.modify and mail.google.com. `gmail.labels` is the only non-sensitive one in the set, and it cannot read mail. So even Monitor mode pulls HISN into restricted-scope verification plus CASA. `gmail.modify` covers Flag, Quarantine and Block (trash) and is the scope Google intends for apps that do not permanently delete mail. `https://mail.google.com/` should be avoided.

### Cited Findings
- Classification table from Google's Gmail scopes page (no date shown, retrieved 2026-12-15) — [Gmail API scopes](https://developers.google.com/workspace/gmail/api/auth/scopes):
  - `gmail.labels`: "View and edit email labels". **Non-sensitive**.
  - `gmail.send`: **Sensitive**.
  - `gmail.addons.current.message.metadata` and `gmail.addons.current.message.readonly`: **Sensitive**. `gmail.addons.current.message.action` and `gmail.addons.current.action.compose`: **Non-sensitive**.
  - `gmail.readonly`: "View email messages and settings". **Restricted**.
  - `gmail.metadata`: metadata such as labels and headers, not the body. **Restricted**.
  - `gmail.modify`: read, compose and send, "without permanent deletion". **Restricted**.
  - `https://mail.google.com/`: full access including permanent delete. **Restricted**. Google's note: "Request this scope only if your application needs to immediately and permanently delete threads and messages."
  - `gmail.insert`, `gmail.compose`, `gmail.settings.basic` and `gmail.settings.sharing` are all **Restricted**. Operations under `gmail.settings.sharing` are "restricted to administrative use only".
- Google's restricted-scope list for the Gmail API includes `mail.google.com` (with IMAP/SMTP/POP3) and the `gmail.*` scopes above — [Restricted scopes list](https://support.google.com/cloud/answer/13464325).
- If restricted-scope data is stored or transmitted on servers, "you must go through a security assessment" — [Gmail API scopes](https://developers.google.com/workspace/gmail/api/auth/scopes).
- Quota-unit costs relevant to each mode: `messages.modify` 5, `messages.batchModify` 50, `messages.trash` 20, `labels.create` 5 — [Gmail API quota](https://developers.google.com/workspace/gmail/api/reference/quota).

### Inferences
- Proposed mapping (inferred from the scope descriptions; confirm against each method's "Authorization scopes" section in the API reference before submission):
  - **Monitor (read only):** `gmail.readonly`. `gmail.metadata` is also Restricted, and headers alone are too little for URL and attachment analysis, so it saves no verification work.
  - **Flag (add label):** `gmail.modify`, needed for `messages.modify`/`batchModify` to add a label to a message. Optionally add `gmail.labels` to create the "HISN-Flagged" label. As I understand the API, `gmail.labels` alone manages label objects but cannot apply them to messages.
  - **Quarantine (move to a label/folder):** `gmail.modify`. Add a "HISN-Quarantine" label and remove `INBOX` with `messages.modify`.
  - **Block (move to trash, never hard delete):** `gmail.modify` with `messages.trash`. Do **not** request `https://mail.google.com/`: Google says to request it only for immediate permanent deletion, and requesting it would weaken the "never hard delete" promise HISN makes to customers.
- Practical recommendation: request `gmail.modify` + `gmail.labels` once for every mode, and enforce the mode in HISN itself. Alternatively, run Monitor-only customers on a separate client that holds only `gmail.readonly`. Either way, verification and CASA are required because all the options are Restricted. A narrower scope set reduces review friction (Google asks why narrower scopes are not enough) but does not avoid CASA.

### Gaps
- I did not fetch the per-method reference pages (users.messages.modify / trash) to quote their exact authorized-scope lists. The mapping above is inference and should be confirmed.

## 2. What does OAuth app verification require for restricted scopes in 2026? (CASA tier, assessors, cost, duration, annual re-assessment, Limited Use)

### Takeaway
A multi-customer SaaS with restricted Gmail scopes needs three things, in order:
1. Brand verification.
2. Restricted-scope verification: a demo video, a justification for each scope, and a privacy policy compliant with Limited Use.
3. A CASA security assessment by a Google-empanelled, App Defense Alliance (ADA) authorized lab, repeated every 12 months from the date of the Letter of Validation (LOV).

Google estimates about 6 weeks for restricted-scope review (not guaranteed). Tier-2 CASA has commonly cost about US$540-$1,800 through TAC Security's Google-negotiated pricing (secondary sources). Google's help pages now describe assurance levels "AL1/AL2" rather than tiers 2/3.

### Cited Findings
**Process and timelines (Google, primary)**
- Steps: confirm no exception applies, verify authorized domains in Search Console, and complete brand verification ("Verify Branding", typically 2-3 business days if branding changed). Then submit an Unlisted YouTube demo video showing the consent flow, the client ID and how each restricted scope is used, and explain "why narrower scopes aren't sufficient". Restricted-scope verification "can potentially take several weeks" — [Restricted scope verification](https://developers.google.com/identity/protocols/oauth2/production-readiness/restricted-scope-verification).
- Google's FAQ estimates: brand verification 2-3 business days, sensitive-scope verification 10 business days, **restricted-scope verification 6 weeks**, "these estimates are not guaranteed". "All Google Cloud projects that access restricted scopes must be submitted for verification"; "You won't be required to get a security assessment for projects with no restricted scopes"; "the security assessment must be done once a year" — [OAuth verification FAQ](https://support.google.com/cloud/answer/13463817?hl=en).

**Security assessment / CASA (Google, primary)**
- Apps accessing restricted data via a third-party server "must go through a security assessment from Google-empanelled security assessors" using the ADA CASA framework, and must "complete a security assessment at least every 12 months" — [Restricted scope verification](https://developers.google.com/identity/protocols/oauth2/production-readiness/restricted-scope-verification).
- "Applications are assigned to either the AL1 or AL2 assurance level" based on user count, scopes and other signals. Apps validated at AL2 stay at AL2 in later years. "All applications must be revalidated every year." The assessor issues an LOV. The CASA "accelerator" maps existing certifications to reduce the checks. Google's Trust & Safety team contacts you to start — [Security Assessment](https://support.google.com/cloud/answer/13465431?hl=en).
  - **Possible change flag:** older material (and search-result summaries of Google pages) talk about "Tier 2 / Tier 3". The current page uses AL1/AL2. Treat these as a renaming that should be confirmed with Google.
- Annual recertification: "Apps that access restricted scopes are required to complete a security assessment every 12 months... calculated from the effective date of the app's previous Letter of Validation (LOV)". The reassessment must be "a comprehensive test of your app, regardless of any changes made to the app" — [Annual Recertification](https://support.google.com/cloud/answer/13463816?hl=en).
- A search-engine summary attributed the following to Google's help pages: duration "2-3 weeks for tier-2... 4-6 weeks for tier-3", fees to the assessor "ranging from $500 to $4,500 USD", and use of HITRUST/SOC 2/ISO 27001 through the accelerator with an authorized assessor. **I could not confirm this text when fetching** [Annual Recertification](https://support.google.com/cloud/answer/13463816?hl=en) (the fetched page is 3.5k characters and lacks it). Treat it as unverified.
- ADA's CASA page: certification "is handled through the Alliance's authorized labs". Review depth is "set by your assurance level". Requirement areas are authentication, session management, access control, communications, data validation/sanitization and configuration. The page has no date and no prices — [ADA CASA](https://www.appdefensealliance.org/standards/casa).

**Cost (secondary, vendor and community)**
- A Google Apps Script community thread (Jan 2025) reports that the Tier-2 self-scan is no longer offered and that Google negotiated a discounted Tier-2 rate with TAC Security (about $540/yr). Other authorized labs may be used — [Apps Script community thread](https://groups.google.com/g/google-apps-script-community/c/XgsHT2Fr7u8) (secondary, user-reported).
- A comparison page lists TAC Security Tier 2 at $540/app (basic), premium up to about $1.8k, Tier 3 about $4,5k, and Tier 2 timing about 1-3 weeks — [SwitchLabs CASA pricing](https://www.switchlabs.dev/post/casa-tier-2-tier-3-security-review-providers-pricing-and-the-cheapest-option) (secondary, vendor-affiliated).
- A developer reports paying $720 for TAC's unlimited-revalidation plan and passing Tier 2 — [dev.to: My SaaS passed CASA Tier 2](https://dev.to/rem4ik4ever/my-saas-passed-casa-tier-2-assessment-and-yours-can-to-here-is-how-1b20) (secondary, anecdotal).
- NCC Group runs a CASA intake questionnaire, which suggests it is another assessor — [NCC Group CASA](https://www.nccgroup.com/campaign/forms/casa/questionnaire) (secondary).

**Limited Use / Workspace API User Data Policy (Google, primary)**
- Permitted Gmail restricted-scope application types include "Applications that use information from emails to provide reporting or monitoring services" and productivity enhancements. There is **no explicit "email security" category** — [Workspace API User Data Policy](https://developers.google.com/workspace/workspace-api-user-data-developer-policy).
- Limited Use rules:
  - No transfer, sale or use of data for ads.
  - Humans must not read user data except with explicit consent, for aggregated/anonymized operations, **for security purposes**, or for legal compliance.
  - No transfers except for user-facing features, security, legal compliance, or mergers.
  - No use of data to train or improve generalized AI/ML models; only a model personalized to that user is allowed.
  - Security incidents must be reported to security@google.com.
  - Restricted scopes require CASA.

  Source: [Workspace API User Data Policy](https://developers.google.com/workspace/workspace-api-user-data-developer-policy).
- The privacy policy must comply with Limited Use, and use must be limited to what the published privacy policy discloses — [Restricted scope verification](https://developers.google.com/identity/protocols/oauth2/production-readiness/restricted-scope-verification).

### Inferences
- Plan for about **2-4 months end to end**: brand verification, then about 6 weeks of restricted-scope review, then CASA (weeks), with back-and-forth between them. The annual cost for the assessor alone is likely low four figures (USD) at AL1/Tier 2, more at AL2/Tier 3. Internal engineering effort to remediate findings is the bigger cost.
- HISN should present itself under "reporting or monitoring services" and lean on the "security purposes" exceptions for human review of quarantined mail by SOC analysts. Document this in the privacy policy.
- A shared cross-tenant ML model trained on customer Gmail content looks prohibited by the no-generalized-AI/ML-training rule. This is a significant product constraint for a detection engine. Possible routes are heuristics/threat intel, per-customer models, or legal review of what counts as "user data".
- An ISO 27001 or SOC 2 certification, which may also be needed for Saudi NCA/SAMA customers, can be reused through the CASA accelerator.

### Gaps
- I found no official Google or ADA price list. Costs come only from secondary sources.
- I could not confirm whether "Tier 2/3" maps exactly to "AL1/AL2", or the current state of self-scan options in Dec 2026.
- I found no vendor blog from an email-security company (e.g., Abnormal, Material, Avanan) describing its Google verification experience.

## 3. Does a service account with domain-wide delegation (DWD), or a Workspace Marketplace app, avoid verification or CASA?

### Takeaway
For a multi-customer SaaS, no. Google's exceptions cover service-owned data, internal-only apps (the project is owned by the same Workspace org) and personal use. Google states explicitly that for domain-wide installation, brand verification is not required, but "if the app uses restricted or sensitive scopes, app verification is still required". Public Marketplace apps with restricted scopes need OAuth verification plus a security assessment. DWD changes who consents (the customer's admin, not each user). It does not change Google's verification obligation, although I found no single official sentence that names DWD and CASA together.

### Cited Findings
- Verification exceptions:
  - Personal use.
  - Dev/test/staging, which still gets the unverified/tester screen and a 100-user cap.
  - "Service-owned data only" (a service account accessing only its own data, "not user data").
  - "Internal use... only by people in your Google Workspace or Cloud Identity organization" with the Internal user type.
  - **Domain-wide installation:** brand verification not required, but restricted/sensitive scopes still require app verification. Only org admins can allowlist the app.

  Source: [Restricted scope verification](https://developers.google.com/identity/protocols/oauth2/production-readiness/restricted-scope-verification).
- Internal use requires the project to be organization-owned and set to Internal. Admins can mark a third-party app as trusted. Admins can admin-install an **unverified** Marketplace app, and then "access to the app will be granted to all users that have the app installed by the administrator". All apps must still follow the API Services User Data Policy — [When verification is not needed](https://support.google.com/cloud/answer/13464323?hl=en).
- Marketplace: apps must pass OAuth verification and use the narrowest scopes. Apps using restricted scopes must also pass a security assessment. Common rejection reasons are a consent screen set to Internal or Testing status. Marketplace review itself "typically takes several days". After an admin grants scopes domain-wide, users are not prompted again — [Marketplace app review](https://developers.google.com/workspace/marketplace/about-app-review).
- Internal-only Marketplace apps: scopes aren't listed on the consent screen and restricted/sensitive scopes "doesn't require further review by Google". Public apps with restricted scopes need OAuth verification and "might also need" a security assessment — [Configure OAuth (Marketplace)](https://developers.google.com/workspace/marketplace/configure-oauth-consent-screen) (from a search snippet; not fully fetched).
- Admin side of DWD: a super admin registers the client ID and scopes under API controls. Google's best practice is to restrict the scopes and to avoid DWD where possible. Marketplace admin installs grant service-account permissions automatically, with no manual DWD setup — [Domain-wide delegation best practices](https://support.google.com/a/answer/14437356); [Control API access with domain-wide delegation](https://support.google.com/a/answer/162106).
- Community answer (Nov 15, 2026, not identified as Google staff): DWD "does not exempt" a multi-customer SaaS using gmail.readonly. OAuth verification plus CASA is needed. Submit through the OAuth consent screen of the project owning the service account, with the user type set to External, and explain the non-interactive flow — [discuss.google.dev thread](https://discuss.google.dev/t/does-oauth-verification-casa-apply-to-gmail-readonly-via-domain-wide-delegation-only/412371.md) (secondary). A similar unanswered thread also exists — [discuss.google.dev thread 395705](https://discuss.google.dev/t/does-oauth-app-verification-casa-apply-to-a-service-account-using-only-domain-wide-delegation-no-consent-screen-not-on-marketplace/395705).

### Inferences
- **Recommended architecture:** publish HISN as a Google Workspace Marketplace app (admin-install, domain-wide) backed by a service account with DWD for `gmail.modify` (+ `gmail.labels`). This gives one-click admin onboarding, no per-user consent and full-tenant coverage, which is the standard pattern for API-based email security (inference). Still budget for full restricted-scope verification and annual CASA.
- **Technical loophole, not a business plan:** a customer admin can admin-install or trust an unverified app, or configure DWD by hand. That might let early pilots run before verification completes. But it is fragile, the developer policies still apply, and Google may act against an unverified production app. Use it only for design-partner pilots and disclose it to those customers.
- **"Internal" route:** would only apply if each customer created and owned the GCP project (a "bring-your-own-project" deployment). That is operationally heavy, but it is a possible fallback for large government/regulated Saudi customers who will not let a vendor project hold DWD.

### Gaps
- I found no official Google statement that explicitly says "DWD service accounts accessing other organizations' Gmail require CASA". The conclusion rests on the domain-wide-installation exception text plus the general rule.
- I did not confirm Google's enforcement stance on unverified admin-installed apps at scale.

## 4. Push vs polling: users.watch + Cloud Pub/Sub, quotas and rate limits

### Takeaway
Use `users.watch` → Pub/Sub → `history.list` for near-real-time detection. Renew each watch daily (it must be renewed at least every 7 days), and run a periodic `history.list` sweep as a safety net. The quota budget is 1.2M units/min per project and 6,000 units/min per user per project. Fetching full message bodies costs 60 units since the May 1, 2026 quota update, so body fetches dominate the cost at scale.

### Cited Findings
- Push setup:
  - Create a Pub/Sub topic and subscription (push webhook or pull).
  - Grant publish rights to `gmail-api-push@system.gserviceaccount.com`. Orgs with domain-restricted sharing may need an exception for it.
  - Call `users.watch` with `labelIds`/`labelFilterBehavior` (e.g., INCLUDE INBOX). The response returns `historyId` and `expiration`.

  Source: [Gmail push notifications](https://developers.google.com/workspace/gmail/api/guides/push).
- More push behaviour, from the same page:
  - Watch must be re-called "at least once every 7 days"; Google recommends daily.
  - The payload is base64url JSON with emailAddress + historyId. Then call `history.list` from the last known historyId.
  - **Max 1 notification/second per watched user, and excess notifications are dropped.** Avoid loops caused by your own modifications.
  - Notifications can be delayed or dropped, so fall back to periodic `history.list`.
  - `users.stop` ends watches.

  Source: [Gmail push notifications](https://developers.google.com/workspace/gmail/api/guides/push).
- Quotas: **1,200,000 quota units/min per project** and **6,000 units/min per user per project**. Unit costs: messages.get 20, or **60 with format full/raw/html**; messages.list 5; messages.modify 5; messages.trash 20; batchModify 50; history.list 2; watch 100; labels.* 1-5. A limit breach returns HTTP 403 "User rate limit exceeded", so back off exponentially. "As of May 1, 2026, the Gmail API, Google Calendar API, and Google Drive API have updated usage quotas" (previous values not stated) — [Gmail API quota](https://developers.google.com/workspace/gmail/api/reference/quota).
- The same page also mentions Standard/Scaled tier rules for Workspace MCP servers (Standard: 5,000 requests/day per project per product) and a Gmail MCP per-user limit of 15,000 units/min. These apply to the **MCP servers**, not obviously to the REST API — [Gmail API quota](https://developers.google.com/workspace/gmail/api/reference/quota).

### Inferences
- Per-message cost for HISN's pipeline:
  - history.list: 2 units
  - messages.get full: 60 units
  - optional modify (5) or trash (20)
  - total about 65-85 units per inbound message.
- Capacity from that: 1.2M units/min ÷ about 70 ≈ **17k messages/min per GCP project**, before retries. A tenant of 5,000 users receiving about 100 mails/day each produces about 500k msgs/day, which averages about 350/min (peaks higher). So one project can serve several mid-size tenants. Consider sharding across projects for scale, and confirm with Google whether quota increases are available.
- Per-user, 6,000 units/min ≈ 90 full fetches per minute per mailbox. That is ample for normal mail, but bulk back-scans of historical mail must be throttled.
- Request `format=metadata` first (20 units) to pre-filter, and fetch `full`/`raw` only when needed.
- Ignore notifications triggered by HISN's own label changes (filter history types to messageAdded) to avoid loops.
- Watch renewal costs 100 units per mailbox per day, which is negligible.
- Polling-only (`history.list` every N minutes per mailbox) is viable as a fallback. It is cheap at 2 units, but adds detection latency.

### Gaps
- Pre-May-2026 quota values were not stated, so I could not quantify the change. Whether Standard/Scaled tiers apply to REST Gmail API projects is unclear.
- I found no documented limit on the number of concurrent watches per project or on Pub/Sub throughput specific to Gmail.

## 5. Phishing simulation in Google Workspace: allowlisting third-party simulation emails

### Takeaway
Google documents generic mechanisms, not a dedicated "phishing simulation" toggle that I could find:
- An **email allowlist** of sender IPs (Spam, phishing and malware). It keeps mail out of spam, but warning banners can still appear, and suspicious mail can still be rejected or spammed.
- A **custom spam filter with an approved-senders list** with "bypass spam filters", which also suppresses suspicious-message warnings.
- An **inbound gateway** configuration.

Vendors' guides combine these, and Google itself discourages broad allowlists.

### Cited Findings
- Admin console → Apps → Google Workspace → Gmail → Spam, phishing and malware → **Email allowlist**. It needs the Gmail Settings admin privilege and accepts only public IPs (CIDR or comma-separated). Allowlisted mail still likely shows a warning banner (e.g., "This email looks suspicious"). If Gmail deems a message suspicious it can still be rejected or spammed. An IP that is also configured as an inbound gateway won't be added to the allowlist — [Add IP addresses to allowlists in Gmail](https://support.google.com/a/answer/60751?hl=en).
- Custom spam filter: an approved-senders list (domains/addresses) can bypass spam filters, and warnings about suspicious messages aren't displayed for those messages — [Add custom spam filters](https://support.google.com/a/answer/2368132?hl=en); also [Allowlists, denylists, and approved senders](https://support.google.com/a/answer/60752?hl=en).
- Google's security-health guidance recommends admins not configure email allowlist IPs, to reduce spoofing/phishing risk — [Monitor the health of your Gmail settings](https://support.google.com/a/answer/7490901?hl=en) (via search summary).
- Vendor practices (secondary):
  - Trend Micro: allowlist the sending IPs plus configure them as an inbound gateway to suppress banners, and note that the IPs change — [Trend Vision One allow list](https://docs.trendmicro.com/en-us/documentation/article/trend-vision-one-set-up-google-workspace-allow-list).
  - Living Security: header-based allowlisting as an alternative to IPs — [Living Security](https://www.livingsecurity.com/support/how-to-whitelist-an-ip-address-in-google-workspace-for-living-security-phish).
  - Changes can take up to 24h, and GoldPhish suggests enabling bypasses only for the campaign duration — [GoldPhish](https://goldphish.helpscoutdocs.com/article/24-whitelisting-in-google-workspace).
  - Other guides: [Sophos Phish Threat for Google](https://docs.sophos.com/central/customer/help/en-Us/ManageYourProducts/PhishThreat/SetupPhishThreatforGoogle/), [Arctic Wolf MA](https://docs.arcticwolf.com/en/managed-security-awareness-ma/initial-setup/step-4-add-ma-to-email-allowlists/google-workspace).

### Inferences
- HISN's simulation module should send from fixed, published IPs and a dedicated domain, plus a unique signed header. The onboarding wizard should walk admins through creating a scoped spam-filter rule with an approved-senders bypass (or a header-match rule). Use the IP allowlist plus inbound gateway only if banners must be suppressed.
- Because HISN also has Gmail API access, it could alternatively **insert** simulation emails directly into mailboxes via `messages.insert`. That needs the Restricted `gmail.insert` scope, which adds review burden. This is inference only; I did not check whether Google allows it for this purpose.
- HISN's own detection engine must also recognise and exempt its simulation mail (by header/signature) so the product does not quarantine its own campaigns.

### Gaps
- I found no Google admin-help article dedicated to third-party phishing simulation, unlike Microsoft 365's "Advanced delivery" policy. I also did not confirm whether Gmail's Advanced phishing and malware protection (pre-delivery scanning, spoofing protections) has a simulation-specific bypass. Search again if this matters.

## 6. Gmail add-on for a "Report phish" button: requirements and review

### Takeaway
A Google Workspace add-on (Gmail) can read the open message using `gmail.addons.current.message.readonly` (Sensitive) or `.action` (Non-sensitive), avoiding Restricted scopes for the add-on itself. Distribution is through the Workspace Marketplace, which requires OAuth verification for sensitive scopes plus Marketplace app review (several days). Admins can install it domain-wide.

### Cited Findings
- Add-on scopes: `gmail.addons.current.message.readonly`, which reads the current message while the add-on runs (Sensitive); `gmail.addons.current.message.metadata` (Sensitive); `gmail.addons.current.message.action` (Non-sensitive) — [Gmail API scopes](https://developers.google.com/workspace/gmail/api/auth/scopes); [Add-on scopes](https://developers.google.com/workspace/add-ons/concepts/workspace-scopes).
- Google's add-on docs say certain sensitive scopes "may require that your add-on go through OAuth client verification before you can publish it". Google also advises replacing broad `mail.google.com` with narrower scopes — [Gmail add-on scopes](https://developers.google.com/gmail/add-ons/concepts/scopes) (via search summary).
- Marketplace review:
  - Requirements: name ≤50 chars matching the OAuth consent screen name, working privacy policy links, fully functional (not a test), no Google trademarks in branding, accurate screenshots.
  - OAuth verification must be complete. Restricted scopes also need a security assessment.
  - Common failures: the consent screen set to Internal or Testing.
  - Review "typically takes several days", and once an admin grants scopes domain-wide, users aren't prompted again.

  Source: [Marketplace app review](https://developers.google.com/workspace/marketplace/about-app-review).
- Sensitive-scope verification takes about 10 business days — [OAuth verification FAQ](https://support.google.com/cloud/answer/13463817?hl=en).

### Inferences
- Simplest design: the add-on uses only `gmail.addons.current.message.readonly` (or `.metadata` + `.action`). On "Report phish" it sends the message ID and headers to HISN, and the backend, which already has the `gmail.modify` service account, fetches and quarantines the message. The add-on itself then needs only sensitive-scope verification, and CASA is covered by the main app.
- One Marketplace listing could bundle the add-on and the DWD service-account app, so a single verification and assessment covers both. This needs confirmation.
- Gmail already has a built-in "Report phishing" action that sends reports to Google. HISN's button is complementary: it routes the report to the customer's SOC/HISN.

### Gaps
- I found no official Google requirements specific to "report phishing" add-ons. I also did not confirm whether combining an add-on and a DWD service account in one Marketplace listing affects review.
