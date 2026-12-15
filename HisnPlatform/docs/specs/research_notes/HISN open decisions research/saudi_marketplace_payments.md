# Saudi marketplace payments for HISN: collect, hold, and pay out with commission (as of December 2026)

Scope: inputs to decisions D4 (payment flow and holding funds) and D5 (commission, VAT and payouts). Research date: 2026-12-15. **Not legal or tax advice.** Items marked [LAWYER] or [TAX ADVISER] need professional confirmation before launch. "Primary" means an official regulator or vendor document. "Secondary" means a law firm, Big-4 or vendor blog.

---

## 1. Moyasar capabilities (one-off payments, auth/capture, refunds, splits, payouts, fees)

### Takeaway
Moyasar's public API supports one-off payments, authorize-only with full or partial capture, void, refund, and a `splits` array on payments. Splits are limited to "aggregation merchants" (platforms), and every recipient must pass KYC with Moyasar first, so they need a commercial agreement. The separate Payouts API sends money from the merchant's **own bank account or wallet** (Al Rajhi, SNB, STC Pay), not from the Moyasar balance. Its live use needs bank B2B enablement and setup by Moyasar support. Pricing is not published.

### Cited Findings
- Create Payment supports `manual: true` on card, token, Apple Pay and Samsung Pay sources. The field description reads "Controls if the payment is authorized only without capturing", and the resulting status is `authorized` (primary) — [Moyasar Create Payment](https://docs.moyasar.com/api/payments/01-create-payment)
- The capture endpoint captures "in full or for a partial amount". `amount` is optional and must be at most the authorized amount (primary) — [Moyasar Capture Payment](https://docs.moyasar.com/api/payments/06-capture-payment)
- Moyasar does not state an authorization expiry window. The docs say only that the merchant must capture before the issuer voids the authorization. If the issuer voids it, Moyasar keeps the status `authorized` and does not update it (primary) — [Moyasar Capture Payment](https://docs.moyasar.com/api/payments/06-capture-payment); [Create Payment](https://docs.moyasar.com/api/payments/01-create-payment)
- Separate Void (`/api/payments/07-void-payment`) and Refund (`/api/payments/05-refund-payment`) endpoints exist. The `refunded` response field is "less than or equal to the payment amount", which implies partial refunds (primary) — [Moyasar Create Payment](https://docs.moyasar.com/api/payments/01-create-payment)
- Create Payment accepts `splits[]`. Each split has `amount`, `recipient_id` (an Entity, Platform or Beneficiary ID), `reference`, `description`, `fee_source` (which split bears the processing fees) and `refundable` (default true, meaning the split is reversed on refund). `recipient_type` is returned only for entities created after 2025-10 (primary) — [Moyasar Create Payment](https://docs.moyasar.com/api/payments/01-create-payment)
- The Moyasar payment-splitting guide (seen only on a staging mirror; the production page could not be reached) describes three split targets. "Entity" is the merchant making the payment. "Platform" is the platform that entity is registered under. "Beneficiary" is a third party set up with Moyasar in advance. All targets are legal entities that must pass Moyasar KYC, and **splitting is limited to aggregation merchants** (secondary or unverified, staging mirror) — [Moyasar split docs (staging mirror)](https://platform-docs-staging.pages.dev/guides/payment-splitting/introduction)
- Moyasar publishes "Terms and Conditions for Electronic Payment Services via Platforms", which define a "Second Party" (the merchant or beneficiary who receives payments through the gateway). This indicates a formal platform/sub-merchant contract model (primary, not read in full) — [Moyasar platform T&Cs](https://moyasar.com/en/resources/platform-terms-and-conditions/)
- The Payouts API "allows you to easily send payouts from your bank account or digital wallet to any beneficiary" and "does not allow you to transfer your current balance at Moyasar to your bank account". Supported sources are Al Rajhi Bank and SNB, plus STC Pay, with URPay listed as "soon" (primary) — [Moyasar Payouts intro](https://docs.moyasar.com/guides/payouts/introduction)
- Live payout accounts are created by the Moyasar team, not through the API. The merchant asks its bank or wallet to enable B2B service and sends the B2B details to Moyasar support. Channels are chosen automatically (internal, IPS, SARIE). Payout statuses are initiated, paid, failed and canceled (per search-result summary of Moyasar docs) — [Moyasar Payouts quick start](https://docs.moyasar.com/guides/payouts/quick-start); [Create Payout](https://docs.moyasar.com/api/payouts/04-create-payout)
- Fees: Moyasar's FAQ directs users to sales for pricing. Third-party sites quote about 2.5% for mada and 2.9% for Visa/Mastercard, but none trace these to Moyasar (secondary, unverified) — [Moyasar FAQ](https://moyasar.com/en/resources/faqs/); [startupik 2026](https://startupik.com/saudi-payment-gateway-fees-startups-2026/)
- SAMA's Rulebook caps the mada e-commerce merchant service charge at 1.75% (interchange 0.70%), per a search-result summary (primary, not fetched directly) — [SAMA Rulebook mada e-commerce](https://www.rulebook.sama.gov.sa/en/node/4689)

### Inferences
- Card authorizations typically expire within about 7 days (issuer-dependent; this is general industry knowledge, not stated by Moyasar). That is too short for a consultation that may take weeks. **Authorize-then-capture-on-closure is unsuitable as the main holding mechanism.** It could only cover a short window, such as the period between quote acceptance and the consultant accepting the ticket.
- A realistic Moyasar design is to capture at payment and then either:
  - (a) use `splits` with the consultant as a Moyasar-KYC'd Beneficiary and HISN as Platform/Entity, which needs aggregation-merchant onboarding and does not clearly support delayed release on "both confirm closure"; or
  - (b) let funds settle to HISN's own account and pay consultants through the Payouts API from HISN's Al Rajhi or SNB account. In (b), HISN itself holds the funds, which raises the regulatory question in section 3.
- Splits require each recipient to be a KYC'd legal entity. Individual freelance consultants may not qualify as split Beneficiaries without a commercial registration or freelance document. [Confirm with Moyasar]

### Gaps
- Exact authorization validity window, refund time limits, and partial-refund count limits on Moyasar.
- Whether Moyasar splits can be **delayed or held** and released later through the API (no evidence found), and whether individuals can be Beneficiaries.
- The production page for payment splitting (only a staging mirror was readable), and the aggregation-merchant eligibility criteria and fees.
- Official Moyasar pricing, payout fees and payout limits.

---

## 2. Alternatives in KSA (Tap, HyperPay, PayTabs, Checkout.com, Stripe Connect)

### Takeaway
Tap Payments has the most clearly documented marketplace product, with KSA-specific examples. It offers sub-merchant "destinations", instant or **delayed** split (funds held in the marketplace wallet until the platform allocates them through the API), and payouts to retailer IBANs after Tap KYC. PayTabs documents "Split Payouts". Stripe Connect is **not confirmed** for Saudi-incorporated platforms. HyperPay and Checkout.com KSA marketplace features were not verified.

### Cited Findings
- Tap Marketplace lets a platform "accept and split payments" across onboarded retailers. Each retailer gets a `destination_id`, and the platform sets its fee per transaction (primary) — [Tap Marketplace overview](https://developers.tap.company/docs/marketplace-overview)
- Tap supports two split models (primary) — [Tap Marketplace overview](https://developers.tap.company/docs/marketplace-overview)
  - **Instant split:** a `destinations` object on the Charge.
  - **Delayed split:** the full amount goes to the marketplace wallet with payouts disabled. After reconciliation, the marketplace allocates the retailer share using the Update Charge API, and must register itself as a retailer to pay out its own commission.
- Tap's fee and the VAT on that fee come off the total before the retailer's share. The marketplace carries the liability, including chargebacks. Retailer KYC covers CR or trade licence, owner ID, and IBAN certificate. KSA data is validated even in test mode. Standard Visa/Mastercard settlement is about 5 business days, and retailer payouts must be activated by Tap (primary) — [Tap Marketplace overview](https://developers.tap.company/docs/marketplace-overview)
- Tap describes itself as a licensed payment institution for Saudi businesses (vendor statement) — [Tap KSA](https://www.tap.company/en-sa/products/fintechs); [Tap MENA marketplace guide](https://blog.tap.company/marketplace-payments-mena-guide)
- PayTabs has Split Payouts API docs, which describe initiating a split payout request (primary, not read in detail) — [PayTabs Split Payouts](https://docs.paytabs.com/PT2-API-Endpoints/Deposit-and-Payouts/Split-Payouts/Step-2-Initiating-Payout-Requests/Step-2-Initiating-Split-Payout-Request-Landing)
- Stripe: sources conflict on whether Saudi businesses can sign up. No official Stripe Connect KSA page was found. Stripe's own docs say only that in KSA "Stripe only supports collecting VAT for digital services" (that page is about Stripe Tax) — [Stripe Tax KSA](https://docs.stripe.com/tax/supported-countries/asia-pacific/saudi-arabia); [startupik 2026 (says not available)](https://startupik.com/saudi-payment-gateway-fees-startups-2026/)
- Checkout.com documents platform (PayFac) sub-entity processing, but KSA availability for this was not confirmed — [Checkout.com platforms](https://www.checkout.com/docs/platforms/for-payfac/process-sub-entity-payments/process-payments-on-a-full-account.md)

### Inferences
- Tap's delayed-split model maps most directly onto "hold until both confirm closure, then release consultant share and keep 15%". The funds sit in a **PSP-held** marketplace wallet rather than HISN's bank account, which is the regulatory point that matters in section 3.
- Comparison (interpretation):

| Provider | Marketplace split | Delayed release | Payout to sub-merchant IBAN | Public KSA evidence |
|---|---|---|---|---|
| Moyasar | Yes (`splits`, aggregation merchants only) | Not documented | Payouts API from own bank account; split beneficiaries paid by Moyasar | Strong (Saudi PSP) |
| Tap | Yes (destinations) | Yes (delayed split) | Yes, after Tap KYC | Strong |
| PayTabs | Split payouts documented | Unclear | Yes (per docs title) | Medium |
| HyperPay | Not verified | Not verified | Not verified | Gap |
| Checkout.com | Platforms/PayFac | Unclear | Unclear | KSA unverified |
| Stripe Connect | Yes globally | Yes globally | n/a | KSA **not confirmed** |

### Gaps
- HyperPay marketplace or split product: no source found.
- Tap's KSA marketplace pricing and contract terms, maximum hold duration in the marketplace wallet, and whether individual freelancers (rather than CR holders) can be retailers.
- PayTabs split payout details and KSA eligibility.

---

## 3. Regulatory: does holding funds for later disbursement require a SAMA licence?

### Takeaway
Under the Law of Payments and Payment Services and its Implementing Regulations (13 June 2023), no one may provide payment services in KSA without a SAMA licence. Collecting money from companies and later paying it to third-party consultants is plausibly a payment service (money remittance or e-money-like holding). The Article 7 exclusions include a **commercial agent** carve-out, but no Saudi guidance clarifies how it applies to two-sided marketplaces. The lowest-risk design is to keep funds within a licensed PSP's marketplace or split product (Moyasar platform or Tap marketplace) so HISN never holds client money in its own account. [LAWYER]

### Cited Findings
- The SAMA Implementing Regulations for the Law of Payments and Payment Services took effect on issuance and superseded the 2020 PSP Regulations (primary) — [SAMA news](https://sama.gov.sa/en-US/News/Pages/news-853.aspx); [Implementing Regulations PDF](https://www.sama.gov.sa/en-US/LawsRegulations/DocLib/Implementing_Regulations_for_Law_of_Payments_and_Payment_Services-EN.pdf)
- Article 4: no person may provide payment services in the Kingdom without a SAMA licence (secondary summary) — [saudicompliance.com](https://saudicompliance.com/en/insights/how-to-get-sama-payment-licence/); law text: [Law of Payments (MISA copy)](https://misa.gov.sa/app/uploads/2025/08/Law-of-Payments-and-Payment-Services.pdf)
- Article 7 lists 17 services that "do not constitute payment services". They include (primary) — [SAMA Rulebook Art. 7](https://rulebook.sama.gov.sa/en/node/1439)
  - (2) payments from payer to payee "through a commercial agent authorized via an agreement" to negotiate or conclude sales or purchases on behalf of another party;
  - (9) services of technical service providers;
  - (10) limited-network instruments.
- A law-firm note says there is "no clarity" in the new regulations about which services fall under the technical service provider exclusion (secondary) — [Al Tamimi](https://turtl.tamimi.com/story/65cf466f2e11bd374e41a8b8)
- An analogy from other jurisdictions (EU and UK): the commercial-agent exemption applies only where the platform acts for **either** the payer **or** the payee, not both. US guidance flags holding funds beyond the settlement cycle and paying non-payees as factors that take a platform outside agent-of-payee exemptions (secondary, non-Saudi) — [paytechlaw](https://paytechlaw.com/en/commercial-agent-exemption-zag/); [Shipkevich](https://www.shipkevich.com/marketplaces-payment-facilitators-money-transmission/)
- Tap places the full liability, including chargebacks, on the marketplace even though Tap holds the funds (primary) — [Tap Marketplace overview](https://developers.tap.company/docs/marketplace-overview)

### Inferences
- If HISN receives the company's payment into its own bank account, holds it until both parties confirm closure, then wires the consultant's share, HISN acts for both sides. Following EU/UK reasoning, this is unlikely to fit cleanly within the commercial-agent exclusion. It could be treated as an unlicensed payment service. [LAWYER]
- Safer patterns, in order of preference:
  1. The PSP (Tap delayed split, or Moyasar splits under its platform T&Cs) holds funds and pays the consultant directly. HISN only instructs the release and receives its commission split.
  2. Structure HISN as the consultant's commercial agent (payee-side only), with a written agency agreement and a short, defined settlement window.
  3. HISN buys the service from the consultant and resells it to the company (principal model). Then HISN collects its own revenue and pays its own supplier, which is ordinary commerce, not a payment service. This changes the VAT analysis (section 4) and HISN's liability.
- SAMA has a Regulatory Sandbox (general knowledge). It was not researched here and is not needed if a licensed PSP product is used.

### Gaps
- No official SAMA guidance or FAQ specifically on marketplaces or escrow was found. The commercial-agent condition text was only partly quoted.
- Whether SAMA-licensed escrow or "trust account" products exist for platforms in KSA (for example, bank escrow accounts): not researched.
- The SAMA Fintech Sandbox's current status and eligibility.

---

## 4. Tax: VAT on commission and services, deemed-supplier rules, and ZATCA e-invoicing

### Takeaway
HISN's commission charged to a resident supplier is generally subject to 15% VAT. From **1 January 2026**, amended Article 47 of the VAT Implementing Regulations can make an online marketplace the **deemed supplier**, and therefore liable for VAT on the full ticket price, where the underlying supplier is non-resident or a **resident supplier not registered for VAT**. Unregistered Saudi freelancers are exactly that case, unless HISN's role is limited and the consultant is clearly the contracting supplier. E-invoicing Phase 2 Wave 25 brings taxpayers above SAR 187,500 annual VAT-able revenue (in any of 2022 to 2025) into integration by **1 February 2027**. [TAX ADVISER]

### Cited Findings
- ZATCA published a guideline on deemed suppliers under Article 47 of the VAT Implementing Regulations together with Article 9 of the VAT Law (primary) — [ZATCA Deemed Suppliers guideline PDF](https://zatca.gov.sa/en/HelpCenter/guidelines/Documents/Guideline-for-Persons-Liable-to-Pay-Tax-in-Special-Cases-Deemed-Suppliers.pdf)
- KPMG says ZATCA issued the clarifying guideline on 25 December 2025. The Article 47(3) expansion applies from 1 January 2026, and new Article 47(4) defines an "online marketplace" (secondary) — [KPMG](https://kpmg.com/sa/en/insights/tax-insights/vat-guideline-for-persons-obligated-to-pay-tax-in-special-cases-deemed-suppliers.html); [vatupdate Feb 2026](https://www.vatupdate.com/2026/02/10/saudi-arabia-vat-new-deemed-supplier-rules-for-electronic-marketplaces-effective-january-2026/)
- Grant Thornton (secondary) — [Grant Thornton KSA](https://www.grantthornton.sa/insights/articles-and-publications/vat_and_electronic_marketplace_in_saudi_arabia/)
  - Platforms facilitating supplies by non-resident suppliers, and from 1 January 2026 by resident suppliers "not registered for VAT", act as the deemed supplier.
  - A platform is not a deemed supplier if it only processes payments or only lists or advertises. "The degree of control exercised by the platform is a decisive factor" (pricing, terms, customer interaction, complaints).
  - Deemed-supplier platforms must issue tax invoices showing the platform as supplier. Simplified invoices are allowed below SAR 1,000.
  - Commission charged to a resident supplier is "generally subject to VAT at the standard 15% rate".
- Alvarez & Marsal and PwC (secondary) — [A&M](https://www.alvarezandmarsal.com/node/92006); [PwC amendments](https://www.pwc.com/m1/en/services/tax/middle-east-tax-news-alerts/2025/approved-amendments-to-the-vat-implementing-regulations.html)
  - The marketplace is generally not deemed the supplier where the supplier is clearly identified, contracts are direct, and the marketplace does not control terms, pricing, payment or complaints.
  - The non-resident exemption needs a written agreement naming the non-resident as principal.
- ZATCA's E-commerce VAT guideline and Digital Economy guideline also apply (primary, not read) — [ZATCA e-commerce guideline](https://zatca.gov.sa/en/HelpCenter/guidelines/Documents/Guideline-on-Electronic-Commerce-under-VAT-Provisions.pdf); [Digital economy guideline](https://zatca.gov.sa/en/HelpCenter/guidelines/Documents/Guideline-For-the-Digital-Economy-Sector-under-VAT-Provisions.pdf)
- FATOORA Wave 25 (primary plus secondary) — [ZATCA Wave 25](https://zatca.gov.sa/en/MediaCenter/News/Pages/Wave25-E-invoicing.aspx); [KPMG Jul 2026](https://kpmg.com/us/en/taxnewsflash/news/2026/07/saudi-arabia-e-invoicing-mandatory-for-taxpayers-with-revenue-above-sar-187500.html); [vatupdate](https://www.vatupdate.com/2026/07/27/zatca-announces-wave-25-of-e-invoicing-threshold-halved-to-sar-187500-integration-deadline-1-february-2027/)
  - ZATCA published the criteria on 24 July 2026.
  - The threshold is VAT-able revenue above SAR 187,500 in any of 2022, 2023, 2024 or 2025, half of Wave 24's SAR 375,000.
  - The integration deadline is 1 February 2027.
- Wave 24 (threshold SAR 375,000) had a 30 June 2026 deadline (secondary) — [Wafeq](https://www.wafeq.com/en-sa/tax-and-reporting/zatca-wave-24%3A-who-must-comply-by-june-30-2026-and-exactly-what-you-need-to-do); [EY wave 24](https://www.ey.com/en_gl/technical/tax-alerts/saudi-arabia-announces-24th-wave-of-phase-2-e-invoicing-integration)

### Inferences
- Phase 1 e-invoicing (generation) has applied to all VAT-registered resident taxpayers since December 2021 (general knowledge). Once HISN registers for VAT, it must issue compliant e-invoices for subscriptions and commissions. It must integrate with FATOORA (Phase 2) once it falls into a notified wave. A new small SaaS falls into a wave only after its revenue crosses a wave threshold and ZATCA notifies it (at least 6 months' notice, per secondary sources).
- Mandatory VAT registration is triggered at SAR 375,000 annual taxable supplies, with voluntary registration from SAR 187,500 (general knowledge, not re-verified here). [TAX ADVISER]
- **Key design implication for D5:** if HISN sets the fixed quote, controls terms and complaints, and collects payment, it may be the deemed supplier for tickets delivered by unregistered Saudi freelancers or non-resident consultants. HISN would then owe 15% VAT on the **whole ticket price**, not just the 15% commission. Options:
  - price tickets VAT-inclusive with the VAT borne by HISN;
  - require consultants to be VAT-registered;
  - minimise HISN's control so the consultant is the supplier.
- The commission charged to VAT-registered resident consultants carries 15% VAT, and HISN must issue a tax invoice to the consultant for it.

### Gaps
- Whether B2B cybersecurity consultancy delivered partly offline counts as a facilitated "electronic" supply under Article 47 (the sources speak of "goods or services" generally).
- Official Article 47 text was not read directly (law-firm summaries only, which vary slightly).
- Withholding tax on payments to non-resident consultants: one source cites 20%, unverified. [TAX ADVISER]

---

## 5. Freelance consultants: freelance.sa and non-Saudi consultants

### Takeaway
The Freelance Work Document (freelance.sa, MHRSD) is available to **Saudi nationals** (aged 18 to 60, per secondary sources). Non-Saudis cannot obtain it. Non-Saudi residents generally need an employer or sponsor arrangement or a company (for example, an Entrepreneur licence). Non-residents are an ordinary cross-border B2B relationship, with possible withholding tax. Verification of these points relies largely on secondary sources.

### Cited Findings
- Saudi citizens aged 18 to 60 can apply for the freelance document. It is distinct from Entrepreneur licences for non-Saudis (secondary) — [Motaded](https://motaded.com.sa/blog/saudi-freelance-regulations-guide); [Qoyod](https://www.qoyod.com/en/blog/labor-market/what-is-a-freelance-work-document-sa/)
- MHRSD published a user guide for the freelance platform (Aug 2026). The process uses a Nafath login and document upload (primary, details not extracted) — [HRSD freelance platform user guide](https://www.hrsd.gov.sa/sites/default/files/2026-08/dlyl-almstkhdm-lmnst-al-ml-alhr---tqryr-anjlyzy.pdf)
- Engaging a specialist outside KSA remotely is "simply an international B2B commercial relationship". Typical pre-payment documents are ID or passport, freelance permit (Saudis), tax certificate if any, bank details, signed contractor agreement and KYC (secondary, vendor) — [RemotePass](https://www.remotepass.com/country/saudi-arabia/contractor-rules); [Mellow](https://mellow.io/news-and-articles/hire-independent-contractor-saudi-arabia-2026-7394)
- Tap marketplace KYC requires a CR or trade licence for retailers, which may exclude individuals holding only a freelance document (primary) — [Tap Marketplace overview](https://developers.tap.company/docs/marketplace-overview)

### Inferences
- Onboarding tiers for D4/D5:
  - Saudi freelancers: collect the freelance document number, national ID (via Nafath if possible) and an IBAN in their own name.
  - Consultants operating via a company: collect the CR and VAT number.
  - Non-Saudi residents: only through a licensed entity or employer, not as individual freelancers. [LAWYER]
  - Non-residents: possible withholding tax and deemed-supplier VAT. Consider deferring them for the MVP.
- PSP KYC rules for split or payout recipients may be stricter than the freelance-permit rules. Confirm with Moyasar or Tap whether a freelance-document holder can be a beneficiary.

### Gaps
- An official freelance.sa list of eligible professions (is cybersecurity consulting listed?), and any obligation on platforms paying freelancers.
- Whether non-Saudi residents can legally provide freelance services through a platform under 2026 MHRSD rules.

---

## 6. PDPL: storing consultant identity, IBAN and certifications; cross-border transfers

### Takeaway
The PDPL applies in full, with SDAIA as regulator. Cross-border transfers are allowed under the Transfer Regulation (in force 14 September 2024) with safeguards: SDAIA standard contractual clauses (SCCs), binding corporate rules (BCRs), and risk assessments. A **draft amendment (consultation 6 October to 5 November 2026)** would add an express in-Kingdom **storage requirement**. It would also make controller registration mandatory for those transferring data abroad or processing sensitive data. HISN should plan KSA hosting for consultant PII and IBANs. [LAWYER]

### Cited Findings
- The Regulation on Personal Data Transfer Outside the Kingdom came into force on 14 September 2024. It requires a risk assessment where SCCs are used or where sensitive data is transferred continuously or at scale. SDAIA issued SCCs, BCR guidance and a risk-assessment methodology (Feb 2025) (secondary) — [King & Spalding](https://www.kslaw.com/insights/articles/international-personal-data-transfers-under-saudi-arabias-data-protection-law); [Clyde & Co Mar 2025](https://www.clydeco.com/en/insights/2025/03/update-on-saudi-arabia-risk-assessment-guidelines); [Baker McKenzie](https://insightplus.bakermckenzie.com/bm/data-technology/saudi-arabia-updates-data-transfer-regulations-and-introduces-the-first-set-of-standard-contractual-clauses)
- The draft Implementing Regulation amendments of October 2026 (secondary) — [Clyde & Co Oct 2026](https://www.clydeco.com/en/insights/2026/10/sdaia-publishes-draft-amendments-to-the-pdpl)
  - Article 23 would require controllers to "store personal data within the Kingdom", while still permitting compliant transfers.
  - Article 34 would make registration mandatory for controllers whose core activities need personal data processing, that process sensitive data, or that transfer or disclose data outside KSA.
  - The consultation ran from 6 October to 5 November 2026. If adopted, the amendments take effect 60 days after Gazette publication, and no publication date has been set.
- US Trade.gov notes that KSA cross-border data transfer rules are now under enforcement (secondary) — [trade.gov](https://www.trade.gov/market-intelligence/saudi-arabia-ict-cross-border-data-transfer-rules-now-under-enforcement)

### Inferences
- National ID, IBAN and certifications are personal data. "Credit data" is a distinct PDPL category, and IBAN plus payout history may fall within it (interpretation). Apply minimisation:
  - store a PSP beneficiary or destination ID instead of the raw IBAN where possible;
  - encrypt the IBAN at rest;
  - limit retention to the period required by tax and accounting record-keeping;
  - obtain the consultant's acknowledgement of a privacy notice.
- If HISN uses non-KSA cloud regions or offshore subprocessors (email, analytics, error tracking), it needs SCCs plus a risk assessment now. Under the draft, it would need primary storage in KSA and likely registration.

### Gaps
- Whether IBAN or financial data counts as "sensitive" or "credit data" under the PDPL definitions (no source found).
- Final status of the October 2026 draft amendments (not adopted as of the latest source found).
- Sector-specific rules (for example, SAMA or NCA requirements for cybersecurity service data) were not researched.
