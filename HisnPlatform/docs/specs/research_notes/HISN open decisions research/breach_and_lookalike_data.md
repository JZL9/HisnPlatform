# Breach-credential alerts and lookalike-domain data sources for HISN (D9 / F2b), as of 2026-12-15

Research done 2026-12-15 with web search and fetches of primary pages where possible. The "Unverified" tags mark claims taken from training knowledge or secondary sources.

## Q1. Have I Been Pwned (HIBP): domain search API, verification, tiers and pricing, commercial and resale terms, rate limits, notifications

### Takeaway
HIBP fits the "breach name and date only, never passwords" requirement. Domain search returns `{alias: [BreachName,...]}` and never returns passwords, and each breach's `BreachDate` and `AddedDate` are in the breach catalogue. The catch is commercial. A SaaS that monitors **customers'** domains needs a **Pro** plan (from USD 379/month, billed annually, which is USD 4,548/year for 50 domains). Core plans explicitly forbid third-party domain search. Every customer domain must still be verified by its owner, through DNS TXT or an approval email, and the DNS and email verification flows can be driven via API. There are no webhooks below Enterprise.

### Cited Findings
- **Domain search endpoint:** `GET /breachedDomain/{domain}` with the `hibp-api-key` header. The domain must be verified on the account first, or the call returns HTTP 403. The response maps each email alias to breach **names** only, and sensitive breaches are included for verified domains. HTTP 404 means no breached addresses. — [HIBP API v3](https://haveibeenpwned.com/API/v3)
- **No passwords returned:** No endpoint returns a user's password. Pwned Passwords is a separate k-anonymity hash range service. — [HIBP API v3](https://haveibeenpwned.com/API/v3)
- **Breach model fields:**
  - `Name` is a stable identifier.
  - `Title` is a display name and can change.
  - `BreachDate` is approximate.
  - `AddedDate` is when the breach was loaded into HIBP. Use it for "new breach" detection.
  - Other fields: `DataClasses`, `IsSensitive`, `IsSpamList`, `IsStealerLog`, `PwnCount`, `Description`. — [HIBP API v3](https://haveibeenpwned.com/API/v3)
- **Verification methods:** DNS TXT record, a meta tag on the home page, or an approval email to admin@, hostmaster@, info@, security@ or webmaster@. The dashboard also offers manual verification. — [HIBP API v3](https://haveibeenpwned.com/API/v3)
- **Verification via API (Troy Hunt blog, 2026-03-30):**
  - DNS flow: call HIBP to generate a TXT token, publish it, then call HIBP to validate.
  - Email flow: name an alias, and the recipient clicks to approve the domain for the requester's account. The post says this suits MSPs that don't control DNS.
  - The email API is "accessible to all Pro plan subscribers". The DNS API plan requirement isn't stated.
  - Endpoint anchors: `#VerifyDomainViaDns`, `#VerifyDomainViaEmail`.
  - [Troy Hunt blog](https://www.troyhunt.com/passkeys-k-anonymity-searches-massive-speed-enhancements-bulk-domain-verification-api/)
- **Subscribed domains:** `GET /subscribedDomains` (Core and Pro) returns each verified domain with `PwnCount` and the next renewal date. `DELETE /subscribedDomains/{domain}` is Pro only. — [HIBP API v3](https://haveibeenpwned.com/API/v3)
- **Rate limits:**
  - Breach, paste and stealer-log APIs are capped at the subscription's RPM. Over the cap returns HTTP 429 with `retry-after`.
  - Domain search has no official limit, but excessive use can still get HTTP 429.
  - Domain stealer-log APIs have a separate, lower limit.
  - The docs suggest polling the unauthenticated `/latestBreach` endpoint and running domain search only when a new breach appears.
  - A `user-agent` header is mandatory on authenticated calls.
  - [HIBP API v3](https://haveibeenpwned.com/API/v3)
- **Webhooks:** None are documented in API v3, so integration is pull-based. — [HIBP API v3](https://haveibeenpwned.com/API/v3). Enterprise lists "real-time breach callbacks", white-label deployment and no API rate limits, at unpublished pricing. — [HIBP Subscription](https://haveibeenpwned.com/Subscription)
- **Pricing as fetched 2026-12-15 (USD per month, billed annually):**
  - **Free:** domains with up to 10 breached addresses.
  - **Core 1–5:** USD 4.39 to 319 per month, 10 to 1,000 RPM.
    - Max breached addresses per domain: 25 (Core 1), 100 (Core 2), 500 (Core 3), unlimited (Core 4–5).
    - Max domains: 1, 3, 5, 10, 20.
    - Core "do[es] not permit domain search on behalf of third parties" and has no customer-domain monitoring for MSPs, no bulk enrolment and no stealer logs.
  - **Pro 1–5:** USD 379, 699, 1,299, 2,499 and 4,599 per month, for 50, 100, 200, 400 and 800 domains.
    - Pro includes "customer domain monitoring for MSPs", bulk domain enrolment, auto subdomain verification, stealer-log data, multiple API keys and k-anonymity search.
    - Bank-transfer invoices are issued in AUD.
  - **High RPM:** USD 1,150 to 5,833 per month. It is aimed at email search and does not list MSP customer-domain monitoring.
  - [HIBP Subscription](https://haveibeenpwned.com/Subscription)
- **Plan restructure:** The old "Pwned 1–5 / Ultra" plans were replaced by Core, Pro and High RPM in late March 2026. Legacy plans kept working until 2026-08-02. This is from a search-result summary of the [HIBP support article](https://support.haveibeenpwned.com/hc/en-au/articles/15617510034063-What-happened-to-the-old-Pwned-subscription-plans). I could not fetch the article itself (HTTP 403).
- **MSP support news:** CRN Australia reported in 2026 that HIBP now supports MSPs in several paid tiers. — [CRN AU](https://www.crn.com.au/news/2026/cybersecurity/have-i-been-pwned-now-supports-msps) (search snippet only; not fetched)
- **Terms of Use (page says "last updated on 27 October 2026"; its change summary refers to March 2026 changes, an internal inconsistency):**
  - The Permitted Purpose is "running on-demand queries of email addresses and domain names for breaches and pastes".
  - Third-party domain search is prohibited "unless you have purchased a Paid Service which expressly allows you to do so".
  - The domain's owner or controller must have "authorised you to search it".
  - Searching without verification is allowed only under an Enterprise agreement.
  - You must not "resell, sublicense or otherwise make the Services, your API Key or HIBP Data available to a third party" as a product in its own right, nor "build or operate a breach database".
  - You may show results for emails "supplied by, or relating to, your own users, customers or clients" within your own product.
  - [HIBP Terms of Use](https://haveibeenpwned.com/TermsOfUse)
- **Licence:** Breach and paste API data is licensed CC BY 4.0, so HISN must show attribution to HIBP in the UI. — [HIBP API v3](https://haveibeenpwned.com/API/v3)

### Inferences
- **Recommended HIBP architecture:**
  - Run one HISN-owned **Pro 1** account (about USD 4,548/year, up to 50 customer domains), then step up tiers as customers grow.
  - Onboarding: each customer proves domain ownership to HIBP, using HISN's existing DNS TXT verification plus the HIBP DNS-verify API, or the HIBP email-approval API. This doubles as written owner authorisation as the ToS requires.
  - A cron job polls `/latestBreach` or `/breaches`. On a new `AddedDate`, it calls `/breachedDomain/{d}` per domain, diffs against stored results, and alerts the owner with breach `Title`, `BreachDate` and `AddedDate`.
  - Skip or label `IsSpamList` and `IsSensitive` breaches as appropriate.
  - Store only alias and breach name, never data classes beyond display.
- **Core is not compliant for HISN's model:** A cheaper but non-compliant path would use Core plus per-email lookups on staff lists customers upload. The ToS does allow emails "supplied by ... your customers", but Core has only 10–1,000 RPM and HIBP prices Pro specifically for MSP-style domain monitoring. Treat Core as non-compliant for "monitor customer domains".
- **MVP alternative:** Each customer runs their own free or Core HIBP domain subscription and HISN just links to it. That puts zero cost and zero data on HISN, but gives a weak in-product experience.
- **Pricing at pilot scale:** Pro pricing is fixed, not per domain. At pilot scale of under 50 customers, the per-customer cost is high (about USD 91/customer/year at 50 customers) and should be reflected in plan pricing for D9.

### Gaps
- I could not fetch the HIBP MSP support article (HTTP 403). The exact wording on how many customer domains an MSP may enrol, and whether customers must re-verify on renewal, is unconfirmed.
- Whether the DNS-verify API is Pro only or also on Core is not stated in the blog post.
- Enterprise "real-time breach callbacks" have no public pricing or spec.
- No SAR or Saudi-specific pricing or tax handling was found. Invoices are in AUD for bank transfer.

## Q2. Alternatives (SpyCloud, Constella, DeHashed, Intelligence X, Enzoic, LeakCheck): what they return, pricing, ethics, resale terms

### Takeaway
None of the alternatives beat HIBP for HISN's narrow "breach name and date only" need.
- **Enzoic** is the best documented commercial alternative. It has public per-call pricing (free up to 2,000 calls, then USD 0.04 down to 0.005 per call), a Breach Monitoring API with "real-time alerts" for emails and domains, and explicit OEM/managed-service positioning.
- **SpyCloud** and **Constella** are quote-only enterprise or OEM vendors.
- **DeHashed**, **LeakCheck** and **Intelligence X** are search engines over raw leak data that can expose plaintext or hashed passwords. Avoid them for ethical, legal and PDPL reasons.

### Cited Findings
- **Enzoic APIs:**
  - Exposures, Passwords, Credentials, a **Breach Monitoring API** ("monitors emails or domains for new breach exposure", real-time alerts), Identity/PII Monitoring, and a "Cleartext Credentials API" listed in its pricing table (output not described).
  - Enzoic says it "never store[s] or log[s] passwords" submitted, and uses partial-hash checks.
  - Pricing: Startup is free up to 2,000 calls. Business is tiered from USD 0.040 per call down to USD 0.005 per call, billed monthly by card, with a 1M-call cap. Enterprise is custom.
  - The intelligence "can be embedded directly into commercial platforms, security products, and managed services". There is a partner and reseller network, but no resale terms are published.
  - [Enzoic APIs](https://www.enzoic.com/apis/) (page is copyright 2026, no effective date)
- **SpyCloud:**
  - Pricing is quote-only and solution-based. Its API is "tiered by number of queries".
  - It has an MSSP programme for monitoring "hundreds or even thousands of domains on your customers' behalf".
  - Its data includes recaptured credentials, including plaintext passwords from malware or stealer logs. (Unverified, from training knowledge; SpyCloud markets "recaptured plaintext passwords".)
  - Sources: [SpyCloud pricing](https://spycloud.com/pricing/), [SpyCloud MSSP](https://spycloud.com/audience/mssp-mdr/), [SpyCloud FAQ](https://spycloud.com/faq). Search snippets only.
- **Constella:** API, OEM and reseller terms reportedly allow white-label use, and an API partner "can launch a monitoring tier in weeks". There is no public pricing. — search summary only, from secondary sources (Breachsense listicle and PureVPN white-label page). Unverified.
- **DeHashed:**
  - I found no official 2026 price list.
  - Third-party Apify wrappers advertise DeHashed lookups "returning ... plaintext + hashed passwords". One wrapper charges USD 300 per 1,000 records and another USD 0.05 per record (reseller markups).
  - Sources: [Apify DeHashed scanner](https://apify.com/valid_mustang/dehashed-password-breach-scanner), [ethicalhacking.ai](https://ethicalhacking.ai/pricing/dehashed-search-pricing). Secondary sources only.
- **LeakCheck:** An aggregator lists plans "from $2.99/Day", with API access on the basic tier. The data was reportedly taken from LeakCheck's site as of May 2026. — [SpotSaaS](https://www.spotsaas.com/product/leakcheck/pricing) (secondary source)
- **Intelligence X:** Not researched in this pass because of the call budget. From training knowledge (unverified), it is a search engine over leaks, pastes and darknet data, with paid API tiers that return raw leaked documents.

### Inferences
- **Avoid raw-record vendors:** DeHashed, LeakCheck, Intelligence X and similar raw-record search vendors return the leaked rows themselves, which can include passwords, hashes, phones and addresses. Ingesting these would make HISN a processor of unlawfully disclosed personal data and contradict F2b's "never passwords" rule. Some of these vendors' terms may also forbid resale. Exclude them.
- **Enzoic as fallback:** Enzoic is a reasonable secondary or fallback option, for example if HISN outgrows HIBP Pro tiers or needs push alerts. Its per-call model is cheap at pilot scale, but resale and OEM terms need a sales conversation. Confirm that the Breach Monitoring API payload can be restricted to breach name and date.
- **Enterprise vendors are overkill for an MVP:** SpyCloud and Constella fit a later "enterprise/MSSP" tier at quote-only prices. Their core value includes plaintext stealer-log credentials, which conflicts with F2b's no-passwords rule.

### Gaps
- No official DeHashed, LeakCheck or Intelligence X 2026 pricing or API terms were fetched.
- The output of Enzoic's Cleartext Credentials API and the exact Breach Monitoring payload are not documented on the public page.
- SpyCloud and Constella resale terms and pricing are not public.

## Q3. Lookalike-domain detection: CT monitoring, NRD feeds, DNS/MX checks, dnstwist, .sa/.com.sa, Arabic and IDN homoglyphs

### Takeaway
Use a two-pronged approach:
- **Proactive:** Run `dnstwist`, which is Apache-2.0 and usable as a Python library. It generates permutations, including IDN homoglyphs, of the customer's domain across `.sa`, `.com.sa` and common gTLDs, then checks DNS A/NS/MX periodically.
- **Reactive:** Watch Certificate Transparency for certificates whose names match the permutation set or fuzzy-match the brand.

CT access is in flux in 2026:
- crt.sh is unreliable. Its operator acknowledged problems in May 2026.
- Let's Encrypt's RFC 6962 logs were shut down on 2026-02-28 in favour of Static CT (tile) logs.
- I could not confirm Certstream's 2026 status.

I found no public SaudiNIC zone-file or new-registration feed for `.sa`.

### Cited Findings
- **dnstwist:**
  - Licensed Apache-2.0.
  - Has fuzzing algorithms including homoglyph and hyphenation fuzzers, dictionary and TLD-dictionary permutations, and IDN (Unicode) support.
  - Checks DNS registration and detects "rogue MX" hosts.
  - Uses ssdeep or TLSH HTML similarity and pHash screenshot similarity (needs Chromium), plus GeoIP.
  - Callable as a library via `dnstwist.run()`.
  - Notes that registries often reject mixed-script domains.
  - No Arabic-specific handling is mentioned.
  - [github.com/elceef/dnstwist](https://github.com/elceef/dnstwist)
- **Let's Encrypt log retirement:** RFC 6962 logs went read-only on 2025-11-30 and were shut down on 2026-02-28. Let's Encrypt now writes only to Static CT API logs, which serve data as tiles, so monitors written for the RFC 6962 `get-entries` API need updating. — [Let's Encrypt, 2025-08-14](https://letsencrypt.org/2025/08/14/rfc-6962-logs-eol.html), [LE CT logs docs](https://letsencrypt.org/docs/ct-logs/)
- **crt.sh reliability:**
  - Users reported 502/404 errors and erratic performance in 2026.
  - A Sectigo post on 2026-05-28 said crt.sh:443 and :5432 "have been struggling for some time", with new replicas planned.
  - There was an April 2026 Postgres connection-timeout incident, caused by a networking configuration issue.
  - I found no crt.sh statement on Static CT support.
  - Sources: [LE community "crt.sh not updating"](https://community.letsencrypt.org/t/crt-sh-not-updating/247485), [crt.sh group "Revamping crt.sh"](https://groups.google.com/g/crtsh/c/PsNhy2WVXhg), [crt.sh group Postgres timeouts](https://groups.google.com/g/crtsh/c/q3L8KijAJZU). From search summaries; the threads were not fetched individually.
- **Cloudflare CT Monitoring:** Became GA on 2026-08-13 on all plans at no extra cost. It alerts on certificates issued for hostnames **in your own Cloudflare zone**, by email only, with Notifications/webhook integration planned. It does not mention lookalike or typosquat detection or an API. — [Cloudflare blog](https://blog.cloudflare.com/certificate-transparency-monitoring-ga/)
- **CT log lists and libraries:** Google publishes the Chrome CT log list and a list of third-party CT libraries. — [Chrome CT 3p libraries](https://googlechrome.github.io/CertificateTransparency/3p_libraries.html)
- **Certstream:** A Tor Project ticket lists `certstream-python` as a client of `certstream.calidog.io`. The ticket is undated, and I found no 2026 confirmation that the hosted Certstream service is up or down. — [Tor GitLab](https://gitlab.torproject.org/tpo/tpa/team/-/work_items/40677)
- **SaudiNIC:**
  - SaudiNIC is the registry for `.sa` and `.السعودية`.
  - Registrars access it over EPP under licence. I found no published zone-file access programme or newly-registered-domain feed.
  - A CST consultation proposed a "quiet period" on transfers of newly registered `.sa` domains. That concerns transfers, not data access.
  - Sources: [nic.sa regulations](https://nic.sa/en/help/regulation), [nic.sa registrar regulations](https://nic.sa/en/help/registrar-regulation), [CST DNS public consultation PDF](https://www.cst.gov.sa/en/new/publicConsultation/Documents/DNS_PublicConsultationEnglishe.pdf), [SaudiNIC DNSSEC practice](https://nic.sa/en/help/saudinic-dnssec-practice)

### Inferences
- **Proposed F2b design:**
  - Daily job: run dnstwist permutations of the customer's apex (for example `acme.com.sa` becomes `acme-sa.com`, `acrne.com.sa`, `acme.sa`, `acme.com`, `acme.net.sa`, IDN variants), resolve A/NS/MX, and flag newly resolving names.
  - Extra signals: an MX record (phishing or email interception) and HTML or screenshot similarity.
  - Report "first seen" by HISN, not "registration date", unless RDAP/WHOIS returns a creation date.
- **CT matching:**
  - Prefer a self-hosted Static CT tile reader (Go/Python libraries), or a commercial CT search API.
  - Treat crt.sh as best-effort only, with timeouts and retries.
  - Do not build on Certstream's hosted service without confirming it is live.
  - Cloudflare CT Monitoring only covers a customer's own zone, so it doesn't help with lookalikes.
- **gTLD and ccTLD coverage:**
  - For gTLDs (.com, .net and so on), ICANN's CZDS gives approved users daily zone files, which can be diffed to find newly registered domains (NRDs). (Unverified from training knowledge, not fetched this pass.)
  - Commercial NRD feeds such as WhoisXML API and DomainTools also exist. (Unverified, not fetched.)
  - For `.sa` and `.com.sa`, no zone access exists, so HISN must rely on permutation-plus-DNS probing and CT.
- **Arabic-Latin homoglyphs:** Arabic and Latin scripts share few visual confusables. Registries, likely including SaudiNIC for `.السعودية`, disallow mixed-script labels. So the realistic IDN risks are:
  - Latin-Cyrillic or Latin-Greek homoglyphs in gTLDs (for example Cyrillic "а").
  - Arabic-script lookalikes of an Arabic brand under `.السعودية` or Arabic-script gTLDs.

  dnstwist's homoglyph table targets Latin. HISN would need to extend it with Unicode confusables (UTS #39 `confusables.txt`) for Arabic-script brands. (Inference; the claim about SaudiNIC IDN mixed-script policy is unverified.)

### Gaps
- Certstream (calidog) 2026 operational status is unconfirmed.
- I found no SaudiNIC document on zone-file or RDAP bulk access, or on whether `.sa` RDAP returns creation dates.
- ICANN CZDS terms and commercial NRD feed pricing (WhoisXML, DomainTools, Netcraft) were not fetched this pass.
- Commercial CT search APIs (for example SSLMate Cert Spotter, Censys) were not researched for 2026 pricing or terms.
- SaudiNIC's IDN tables for `.السعودية` and its homoglyph or variant policy were not found.

## Q4. PDPL implications of processing employee emails in breach lookups

### Takeaway
Under the Saudi PDPL (fully enforceable since 2024-09-14), work email addresses of identifiable staff are personal data. In F2b, the **customer is the controller** and **HISN is a processor**. HIBP or Enzoic would be a sub-processor outside KSA, which raises cross-border transfer rules. Legitimate interest is available as a lawful basis if a documented legitimate-interest assessment is done. Data minimisation (breach name and date only, no passwords) strongly supports the case.

### Cited Findings
- **Enforcement and regulator:** The PDPL and its Implementing Regulations have been fully enforceable since 2024-09-14. SDAIA is the primary regulator, alongside the National Data Management Office (NDMO). — search summary of [CMS expert guide](https://cms.law/en/int/expert-guides/cms-expert-guide-to-data-protection-and-cyber-security-laws/saudi-arabia) and [Clyde & Co 2024](https://www.clydeco.com/en/insights/2024/01/countdown-to-compliance-with-saudi-arabia-pdpl)
- **Legitimate interest definition:** "any necessary interest of the controller that requires the processing of personal data for a specific purpose, provided it does not adversely affect the rights and interests of the data subject". — [Pinsent Masons](https://pinsentmasons.com/en-gb/out-law/news/new-saudi-data-protection-regime-takes-effect)
- **Legitimate interest conditions:** The purpose must not breach Saudi law, interests must be balanced against data subject rights, and risk mitigations must be identified. The basis cannot be used for sensitive data. A legitimate-interest assessment is required. — [PwC KSA PDPL series part 2](https://pwc.com/m1/en/blogs/pdf/ksa-personal-data-protection-law-series-part-2-.pdf), [Clyde & Co 2023](https://www.clydeco.com/en/insights/2023/09/saudi-arabia-issues-implementing-regulations)
- **Draft amendments (October 2026):** SDAIA published draft amendments to the Implementing Regulations. Their content and status were not verified. — [Clyde & Co, 2026-10](https://www.clydeco.com/en/insights/2026/10/sdaia-publishes-draft-amendments-to-the-pdpl), [Akin Gump](https://www.akingump.com/print/v2/content/1137625/saudi-data-and-ai-authority-proposes-amendments-to-implementing-regulations-of-the-pdpl-10-key-proposed-changes.pdf)
- **Transfer exposure:** HIBP is operated from Australia (bank-transfer invoices in AUD). Domain search sends only the domain name, not individual emails, to HIBP. — [HIBP Subscription](https://haveibeenpwned.com/Subscription), [HIBP API v3](https://haveibeenpwned.com/API/v3)

### Inferences
- **Lower transfer risk with domain search:** HIBP domain search sends only the domain outward, and personal data (aliases) flows inbound to HISN. This is a lower cross-border-transfer risk than per-email lookups, which send each address abroad. Prefer domain search over per-email search, or use HIBP's k-anonymity email search (Pro), to minimise outbound personal data.
- **Controls HISN should implement:**
  - A data processing agreement with each customer naming the breach-data sub-processor.
  - A legitimate-interest assessment template, or ask the customer to confirm theirs.
  - A staff-notice suggestion for customers.
  - Storage limited to alias, breach name, `BreachDate` and `AddedDate`.
  - Retention limits.
  - Owner-only visibility.
  - No password or data-class detail beyond the category list.
  - KSA data residency for stored results.
- **Raw-leak vendors are high risk:** Vendors that return raw leaked records (Q2) would mean processing data obtained unlawfully and potentially sensitive data, which is a high PDPL risk.

### Gaps
- I found no SDAIA guidance specific to employee monitoring or security-purpose processing of employee data.
- The cross-border transfer rules (Transfer Regulation, adequacy list, standard contractual clauses) and whether an Australian sub-processor needs SCCs were not researched in this pass.
- The October 2026 draft amendment content is unverified.
