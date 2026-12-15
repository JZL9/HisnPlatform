# Microsoft 365 / Exchange Online mailbox access via Microsoft Graph for HISN (as of December 2026)

Scope: least-privilege permission design for the HISN modes Monitor (read only), Flag (add a category), Quarantine (move to a dedicated folder that can be released) and Block (move to Deleted Items, never hard delete). Covers admin consent, mailbox scoping, change notifications, message moves, phishing-simulation allowlisting, report-message integration, and publisher verification and certification. Research date: 2026-12-15. Each source's "updated" date is the page's `updated_at` metadata at fetch time.

## 1. Graph permissions per mode. Can Flag or Quarantine work with less than Mail.ReadWrite? Delegated vs application

### Takeaway
Monitor can run on `Mail.Read`, or on `Mail.ReadBasic(.All)` if HISN never needs bodies or attachments, which a content scanner almost certainly does. Flag, Quarantine and Block all need `Mail.ReadWrite`. Microsoft documents `Mail.ReadWrite` as the only permission, delegated or application, for both `PATCH message` (where categories are set) and `POST message/move`. Nothing narrower is documented. A new breaking change takes effect on 2026-12-31: changing subject, body or recipients on non-draft mail will need `Mail-Advanced.ReadWrite*`. HISN's modes do not need that, because categories, flag and move are not among the restricted properties.

### Cited Findings
- Update message (`PATCH /users/{id}/messages/{id}`): the permission for Delegated (work/school), Delegated (MSA) and Application is `Mail.ReadWrite` only. Updatable properties include `categories`, `flag`, `isRead`, `importance` and `inferenceClassification` with no isDraft restriction. `subject`, `body`, the recipients, `internetMessageId` and extended properties are "Updatable only if isDraft = true". Page updated 2026-05-19. — [Update message](https://learn.microsoft.com/en-us/graph/api/message-update)
- message: move: the least-privileged permission is `Mail.ReadWrite` for delegated and application, and the higher-privileged column says "Not available." The page also says the move "creates a new copy of the message in the destination folder and removes the original message". Page updated 2026-05-14. — [message: move](https://learn.microsoft.com/en-us/graph/api/message-move)
- Descriptions from the Exchange RBAC for Applications role table (equivalent to the Graph permissions):
  - `Mail.Read`: "read email in all mailboxes without a signed-in user".
  - `Mail.ReadBasic`: "read email except the body, previewBody, attachments, and any extended properties".
  - `Mail.ReadWrite`: "create, read, update, and delete email in all mailboxes... Doesn't include permission to send mail".
  - `Mail-Advanced.ReadWrite.All`: also covers "contents of non-draft emails".

  Page updated 2026-10-27. — [RBAC for Applications in Exchange Online](https://learn.microsoft.com/en-us/exchange/permissions-exo/application-rbac)
- The same table lists separate `MailboxFolder.Read/ReadWrite.All`, `MailboxItem.Read/ReadWrite.All` and `MailboxItem.Export/ImportExport.All` permissions. These belong to the separate Mailbox import/export API (the `mailbox`, `mailboxItem` and `mailboxFolder` resources), not to the `message` API. — [RBAC for Applications](https://learn.microsoft.com/en-us/exchange/permissions-exo/application-rbac); [Throttling limits – Outlook service resources](https://learn.microsoft.com/en-us/graph/throttling-limits)
- `Mail.ReadBasic.All` (application) is described as reading all message properties except body, previewBody, attachments and extended properties. Admin consent is required. Third-party mirror of the official permission list. — [graphpermissions.merill.net Mail.ReadBasic](https://graphpermissions.merill.net/permission/Mail.ReadBasic)
- An older Microsoft Q&A thread (2022) reports that message change-notification subscriptions failed with `Mail.ReadBasic`/`Mail.ReadBasic.All` but worked with `Mail.Read`. This is unverified for 2026. — [Microsoft Q&A](https://learn.microsoft.com/en-us/answers/questions/767052/mail-readbasic-all-cant-create-message-subscriptio)
- Breaking change, announced 2026-03-26: "enforcement will begin on 12/31/2026". From then on, updates to sensitive properties (subject, body, recipients and others) of non-draft messages through the update methods are blocked unless the app holds `Mail-Advanced.ReadWrite`, `Mail-Advanced.ReadWrite.All` or `Mail-Advanced.ReadWrite.Shared`, all of which need admin consent. `Mail.ReadWrite` stays enough for drafts. The post does not explicitly address categories or move. — [M365 Dev Blog: Graph API updates to sensitive email properties](https://devblogs.microsoft.com/microsoft365dev/graph-api-updates-to-sensitive-email-properties/); [Exchange Team blog](https://techcommunity.microsoft.com/blog/exchange/upcoming-breaking-changes-to-modifying-sensitive-email-properties-via-graph-api/4505227); [Office365itpros commentary](https://office365itpros.com/2026/03/26/sensitive-message-properties-graph/)

### Inferences
- Suggested permission ladder:
  - Monitor: `Mail.Read` (application).
  - Flag, Quarantine, Block: `Mail.ReadWrite` (application).

  No mode needs `Mail.Send`, `Mail-Advanced.*` or `MailboxSettings.*`. Do not rewrite subjects (for example adding an "[EXTERNAL]" tag): after 2026-12-31 that would need `Mail-Advanced.ReadWrite.All`. Use categories instead.
- Flag mode cannot be done with less than `Mail.ReadWrite`, so Flag, Quarantine and Block share one Graph privilege level. The difference between them is a product-policy difference enforced inside HISN, not a Microsoft-enforced one. HISN should state this openly to customers.
- Creating the dedicated quarantine folder (`POST /users/{id}/mailFolders`) most likely also needs `Mail.ReadWrite` (not verified, see Gaps). It is in the same "Mail API" resource family as `message`.
- Delegated vs application:
  - Delegated permissions only act on mailboxes the signed-in user can access, and need a user's refresh token kept per user. That does not fit tenant-wide background scanning.
  - Application permissions with client credentials, ideally certificate-based, fit a SaaS scanner. They are tenant-wide unless scoped (see section 2), which is why scoping matters.

  This is drawn from general Graph architecture and was not separately cited in this pass.

### Gaps
- Could not read the official permissions-reference text for `Mail.ReadBasic.All` (the page is about 620 KB and was truncated). The mirror was used instead.
- The RBAC role table names the role `Mail.ReadBasic`, not `Mail.ReadBasic.All`. The exact mapping was not confirmed.
- The `mailFolder` create permission page was not fetched.
- No current confirmation on whether `Mail.ReadBasic.All` supports message subscriptions in 2026.

## 2. Limiting the app to some mailboxes: RBAC for Applications vs ApplicationAccessPolicy

### Takeaway
RBAC for Applications in Exchange Online is the current mechanism. It "replaces Application Access Policies". The New-ApplicationAccessPolicy docs say not to create new policies. No retirement date for Application Access Policies was found. With RBAC for Applications, the customer's Exchange admin assigns roles such as "Application Mail.ReadWrite" to HISN's service principal, scoped by a Management Scope or an Administrative Unit. The tenant-wide Entra grant must then be removed, because the two are additive.

### Cited Findings
- RBAC for Applications "replaces Application Access Policies". Grants are "independent of the unscoped grants in Microsoft Entra ID". Page updated 2026-10-27. — [RBAC for Applications](https://learn.microsoft.com/en-us/exchange/permissions-exo/application-rbac)
- Setup steps:
  1. Optional resource scope: `New-ManagementScope -RecipientRestrictionFilter ...` or an Entra Administrative Unit.
  2. `New-ServicePrincipal -AppId -ObjectId` (a pointer to the Entra enterprise-app SP; use the Enterprise Applications IDs, not the App Registrations IDs).
  3. `New-ManagementRoleAssignment -Role "Application Mail.Read" -App <id> -CustomResourceScope <scope>` (or `-RecipientAdministrativeUnitScope`).
  4. Verify with `Test-ServicePrincipalAuthorization -Identity <app> -Resource <mailbox>`, which returns InScope true/false.

  Requires the Organization Management role group, or the Exchange Administrator role in Entra. — [RBAC for Applications](https://learn.microsoft.com/en-us/exchange/permissions-exo/application-rbac)
- Supported roles include Application Mail.Read, Mail.ReadBasic, Mail.ReadWrite, Mail.Send, MailboxFolder.*, MailboxItem.*, Mail-Advanced.ReadWrite.All, and the "Mail Full Access" and "Exchange Full Access" bundles. Supported protocols: MS Graph and EWS. — [RBAC for Applications](https://learn.microsoft.com/en-us/exchange/permissions-exo/application-rbac)
- Effective permissions are "a union operation on the permissions from Microsoft Entra ID and the permissions assigned in Exchange Online RBAC". The tenant-wide `Mail.Read` grant must be removed from Entra, or scoping has no effect. — [RBAC for Applications FAQ](https://learn.microsoft.com/en-us/exchange/permissions-exo/application-rbac)
- Limits:
  - Permission changes are cached for 30 minutes to 2 hours. The test cmdlet bypasses the cache.
  - Exclusive management scopes do not restrict app access.
  - Up to 10,000 apps per organization.
  - Autodiscover cannot be used with RBAC application roles.
  - When migrating with a `MemberOfGroup` scope filter, nested group members are out of scope.

  — [RBAC for Applications](https://learn.microsoft.com/en-us/exchange/permissions-exo/application-rbac)
- Migration path from AAP:
  1. Create a scope using `MemberOfGroup -eq '<group DN>'`.
  2. Create the SP pointer.
  3. Assign the scoped role.
  4. Remove the Entra consent.
  5. Remove the AAP.

  Microsoft says the process has "no interruption". — [RBAC for Applications](https://learn.microsoft.com/en-us/exchange/permissions-exo/application-rbac)
- New-ApplicationAccessPolicy page (updated 2026-05-16): "App Access Policies are replaced by Role Based Access Control for Applications... Don't create new App Access Policies as these policies will eventually require migration." Behavior:
  - AccessRight is `RestrictAccess` or `DenyAccess`, and Deny wins.
  - The scope must be a mail-enabled security group or a mailbox. Distribution lists, M365 Groups and shared mailboxes cannot be the scope directly.
  - There is a size limit of roughly 100 to 300 policies.
  - It applies only to permissions granted in Entra.

  — [New-ApplicationAccessPolicy](https://learn.microsoft.com/en-us/powershell/module/exchangepowershell/new-applicationaccesspolicy)
- The 2022 RBAC for Applications preview announcement said AAP would be deprecated after RBAC for Applications reaches GA. No date was found. The related ApplicationImpersonation role was retired, completing on 2025-03-13; that is a different feature. — [Exchange Team blog – RBAC for Apps preview](https://techcommunity.microsoft.com/t5/exchange-team-blog/announcing-public-preview-of-role-based-access-control-for/ba-p/3688228); [ApplicationImpersonation deprecation](https://techcommunity.microsoft.com/blog/exchange/critical-update-applicationimpersonation-rbac-role-deprecation-in-exchange-onlin/4295762)

### Inferences
- Recommended HISN onboarding has two options:
  - **Option A, tenant-wide:** admin consent to `Mail.Read` or `Mail.ReadWrite` in Entra. Simplest, no scoping.
  - **Option B, scoped:** HISN's app registration requests only a minimal Entra permission such as `User.Read.All` for directory lookup, or none, for Mail. The customer then runs a HISN-supplied PowerShell script that does `New-ServicePrincipal`, `New-ManagementScope` or uses an Administrative Unit, and `New-ManagementRoleAssignment -Role "Application Mail.ReadWrite"`. Scoping then works because no Mail permission exists in Entra.
- Because Entra and RBAC grants are a union, offering scoped mode means HISN cannot list `Mail.*` in its statically required permissions for those tenants. Otherwise `/.default` admin consent would re-grant it tenant-wide. A separate app registration for scoped mode may be the cleanest approach (see section 3).
- Mode changes in scoped tenants become `Set-` or `Remove-ManagementRoleAssignment` operations by the customer's Exchange admin. HISN cannot do this itself without Exchange admin rights.
- Plan for the 30-minute to 2-hour cache when changing roles: show "pending" in the UI and verify with an actual Graph call.

### Gaps
- No official retirement or end-of-support date for ApplicationAccessPolicy was found.
- The FAQ promises a consolidated Entra view of RBAC app permissions as "upcoming", with no status.
- Whether Administrative Unit scoping covers shared mailboxes was not confirmed.

## 3. Upgrading and downgrading permissions: incremental admin consent and revocation

### Takeaway
App-only permissions can only be requested through `/.default`. That always asks for every permission currently configured on the app registration, so "incremental" consent for application permissions means editing the app registration and sending the admin back to `/adminconsent`. Removing a permission from the app registration does not by itself revoke an existing grant in a customer tenant. Revocation means deleting the `appRoleAssignment` in that tenant, through `DELETE /servicePrincipals/{resource-SP-id}/appRoleAssignedTo/{id}`, which requires `AppRoleAssignment.ReadWrite.All` or an admin role in the customer tenant.

### Cited Findings
- Admin consent endpoint: `https://login.microsoftonline.com/{tenant}/v2.0/adminconsent?client_id=...&scope=...&redirect_uri=...&state=...`. "In order to request app permissions, you must use the /.default value". With `/.default` the request "function[s] like the v1.0 admin consent endpoint and request[s] consent for all scopes found in the required permissions". A successful redirect returns `admin_consent=True&tenant=...&scope=...&state=...`. Microsoft warns: never use the returned `tenant` value to authenticate or authorize, because it can be spoofed. Page updated 2026-12-05. — [Admin consent protocols](https://learn.microsoft.com/en-us/entra/identity-platform/v2-admin-consent)
- Microsoft's guidance: if you do not want admins to always see a permission on the `/.default` screen, leave it out of required permissions and use dynamic consent. That only works for delegated scopes. — [Admin consent protocols](https://learn.microsoft.com/en-us/entra/identity-platform/v2-admin-consent)
- Revoking an application permission: `DELETE /servicePrincipals/{id}/appRoleAssignedTo/{appRoleAssignment-id}` returns 204. Least-privileged permission: `AppRoleAssignment.ReadWrite.All` (higher: `Application.ReadWrite.All`). Delegated callers need a role such as Privileged Role Administrator, which is the least-privileged role for Microsoft Graph app roles, or Cloud Application Administrator or Application Administrator. Microsoft recommends this endpoint over deleting through `appRoleAssignments`. Page updated 2025-09-04. — [Delete appRoleAssignedTo](https://learn.microsoft.com/en-us/graph/api/serviceprincipal-delete-approleassignedto)

### Inferences
- Because application-permission consent is all-or-nothing per app registration, a common multi-tenant pattern is one app registration per privilege tier:
  - "HISN Monitor" with `Mail.Read`.
  - "HISN Protect" with `Mail.ReadWrite`.

  Upgrade = admin consents to the Protect app. Downgrade = HISN stops using the Protect app, and the admin deletes its enterprise app or the `Mail.ReadWrite` appRoleAssignment. This avoids editing a shared registration that would push re-consent prompts to every tenant. This is a design inference, not a Microsoft mandate.
- Alternative single-app approach: add `Mail.ReadWrite` to the app's required permissions and redirect the admin to `/adminconsent?scope=https://graph.microsoft.com/.default`. Every tenant then sees `Mail.ReadWrite` on any future consent, including Monitor-only customers, which works against least privilege.
- Downgrade should be verified, not assumed. After the customer removes the grant, HISN can read its own token's `roles` claim, which only shows currently granted app roles, to confirm `Mail.ReadWrite` is gone. HISN should not hold `AppRoleAssignment.ReadWrite.All` in customer tenants itself, since that is a very high-privilege permission. Provide a portal link or PowerShell for the admin instead.
- In RBAC-for-Applications (scoped) tenants, upgrade and downgrade are `New-`/`Remove-ManagementRoleAssignment` operations (section 2), not Entra consent.

### Gaps
- No Microsoft doc was fetched that explicitly states "removing a permission from the app manifest does not revoke existing tenant grants". This is widely known behavior but should be confirmed.
- Token `roles` claim caching after revocation (how long old tokens keep working) was not researched. Tokens are typically valid for about 1 hour.

## 4. Change notifications (webhooks) vs delta query polling; lifetimes, rich notifications, throttling

### Takeaway
Use Graph change-notification subscriptions on `/users/{id}/messages` (or the Inbox), plus per-folder delta query as a catch-up and reconciliation mechanism. Mail subscriptions last at most 10,080 minutes (under 7 days), or 1,440 minutes (under 1 day) with rich notifications. Message notification latency is under 1 minute on average and at most 3 minutes. Outlook throttling is per app per mailbox: 10,000 requests per 10 minutes, 4 concurrent requests, and 150 MB of upload per 5 minutes.

### Cited Findings
- Supported message resources: `/users/{id}/messages` and `/users/{id}/mailFolders('inbox')/messages`. Maximum of "1,000 active subscriptions per mailbox for all applications". Page updated 2026-04-07. — [Change notifications overview](https://learn.microsoft.com/en-us/graph/change-notifications-overview)
- Maximum lifetime for Outlook message, event and contact subscriptions is "10,080 minutes (under seven days). For subscriptions with resource data (rich notification subscriptions), subscription lifetime is 1440 minutes (under one day)." Microsoft warns that requests beyond the maximum "will fail" in future. — [Change notifications overview](https://learn.microsoft.com/en-us/graph/change-notifications-overview)
- Message notification latency: average under 1 minute, maximum 3 minutes. Delivery channels: webhooks, Azure Event Hubs, Azure Event Grid. Lifecycle notifications warn about subscription removal or missed notifications. — [Change notifications overview](https://learn.microsoft.com/en-us/graph/change-notifications-overview)
- Rich notifications for messages:
  - Supported on `/users/{id}/messages` and `/users/{id}/mailFolders/{id}/messages`, and require `$select`.
  - Need `includeResourceData=true`, `encryptionCertificate` (Base64 X.509 public key, RSA 2048 to 4096 bits, self-signed is fine) and `encryptionCertificateId`.
  - Payload: a symmetric key encrypted with RSA-OAEP. Verify the HMAC-SHA256 `dataSignature` before decrypting with AES-CBC/PKCS7, where the IV is the first 16 bytes of the key.
  - `validationTokens` JWTs must be checked for audience (your app ID) and for azp/appid `0bf30f3b-4a52-48df-9a82-234910c4a086`, the Graph Change Tracking service.
  - The SP's `appRoleAssignmentRequired` should be false, or Change Tracking must be assigned an app role. Otherwise `validationTokens` is null.
  - Respond 202 immediately.

  Page updated 2026-04-17. — [Change notifications with resource data](https://learn.microsoft.com/en-us/graph/change-notifications-with-resource-data)
- Outlook service limits, per app ID and mailbox combination: "10,000 API requests in a 10-minute period", "Four concurrent requests", and "150 MB upload (PATCH, POST, PUT) in a 5-minute period". Exceeding them for one mailbox does not affect others. JSON batches send at most 4 requests at a time to Outlook. Global limit: 130,000 requests per 10 seconds per app across all tenants. Subscription API limits: 500 write requests per 20 seconds per app per tenant, 2,000 per 20 seconds per app across all tenants. Page updated 2026-11-19. — [Throttling limits](https://learn.microsoft.com/en-us/graph/throttling-limits)
- Delta query for messages:
  - It is per folder: "To track the changes of the messages in a folder hierarchy, you need to track each folder individually".
  - Supports `$select`, `$top`, `$expand`, `$filter` only on receivedDateTime (which caps results at 5,000), `$orderby=receivedDateTime desc`, `changeType=created|updated|deleted`, and `Prefer: odata.maxpagesize`.
  - Deletions come back as `@removed`.

  Page updated 2025-08-06. — [Delta query for messages](https://learn.microsoft.com/en-us/graph/delta-query-messages)

### Inferences
- Architecture:
  - One subscription per protected mailbox on `/users/{id}/mailFolders('inbox')/messages` with changeType=created. Use basic notifications if the full message is fetched anyway, since rich notifications cut the renewal window to under 1 day.
  - Renew every few days.
  - Use lifecycle notifications (`lifecycleNotificationUrl`) to handle `subscriptionRemoved`/`missed` by re-subscribing and running a delta catch-up on Inbox.
- With 10,000 requests per 10 minutes per mailbox, scanning is rarely throttled for normal users. Bulk initial backfills of large mailboxes and shared mailboxes will need backoff and must honor `Retry-After`. The 4-concurrent-requests limit per mailbox is the tighter constraint for parallel workers.
- The webhook endpoint must be public HTTPS and must answer the validationToken handshake within the time limit (not fetched here; Microsoft documents a 10-second response requirement on the webhook delivery page).

### Gaps
- The webhook delivery page (validation timeout, retry policy, `clientState`) was not fetched.
- Whether subscriptions can be created on a custom quarantine folder, to watch for user "release" actions, was not checked.
- No source was found on per-tenant subscription caps for Outlook beyond 1,000 per mailbox.

## 5. Moving messages: move API, Deleted Items vs Recoverable Items, ID stability

### Takeaway
`POST /users/{id}/messages/{id}/move` with `destinationId` (a folder ID or a well-known name such as `deleteditems`) creates a new copy and removes the original. The default REST `id` therefore changes on move. Send `Prefer: IdType="ImmutableId"` on every request, and on subscription creation, to get IDs that stay stable across folder moves within the same mailbox. Moving to Deleted Items is a "delete" in Exchange terms: users can still restore it, and it is distinct from soft delete (Recoverable Items) and hard delete (purge). `internetMessageId` (the RFC 5322 Message-ID) is a header value; Graph lets it be updated only on drafts.

### Cited Findings
- Move "creates a new copy of the message in the destination folder and removes the original message". It returns 201 with the new message resource. The example uses `"destinationId": "deleteditems"`. — [message: move](https://learn.microsoft.com/en-us/graph/api/message-move)
- Outlook item IDs "change... if the item is moved". Immutable IDs (`Prefer: IdType="ImmutableId"`) "will NOT change if the item is moved to a different folder in the mailbox". They do change if the item is moved to an archive mailbox, or exported and re-imported. The header must be sent on every request. Subscriptions must be created with the header to get immutable IDs in notifications. Delta links work with both formats. `translateExchangeIds` converts up to 1,000 IDs at a time. Page updated 2025-08-06. — [Immutable IDs](https://learn.microsoft.com/en-us/graph/outlook-immutable-id)
- `internetMessageId` is "Updatable only if isDraft = true". — [Update message](https://learn.microsoft.com/en-us/graph/api/message-update)
- Exchange terminology:
  - **Delete** = item placed in Deleted Items.
  - **Soft delete** = removed from Deleted Items, or Shift+Delete, into Recoverable Items\Deletions.
  - **Hard delete** = marked for purge.

  The default deleted-item retention in Exchange Online is 14 days, configurable up to 30. With single item recovery or holds, purged items go to Recoverable Items\Purges and remain recoverable by admins for the retention period. Holds stop automatic purging. Page updated 2026-10-22. — [Recoverable Items folder in Exchange Online](https://learn.microsoft.com/en-us/exchange/security-and-compliance/recoverable-items-folder/recoverable-items-folder)
- The Graph well-known folder names include `deleteditems` (shown in the move example). The full list is in the mailFolder resource. — [message: move](https://learn.microsoft.com/en-us/graph/api/message-move)

### Inferences
- **Block mode:** move to `deleteditems`, which is a plain "delete" and user-recoverable. Never call `DELETE /messages/{id}` (which soft-deletes into Recoverable Items) or `permanentDelete`. Deleted Items can be emptied by the user or by retention tags (MRM), after which items go to Recoverable Items for 14 to 30 days. HISN cannot guarantee indefinite recoverability; it should keep its own metadata and evidence copy.
- **Quarantine mode:** create a dedicated folder once per mailbox (for example "HISN Quarantine" under the mailbox root or Inbox) and store its folder ID. Folder IDs are already constant according to the immutable-ID doc. Release = move back to `inbox` or the original `parentFolderId`, which should be recorded before the move. Users can still see and open that folder in Outlook, so it is not a hard quarantine. A hidden folder would need extended properties, which was not verified.
- Store `internetMessageId` as the cross-system correlation key, since it is a stable header that is not rewritten by moves, and store the immutable `id` for Graph operations. Note that `internetMessageId` is not unique across mailboxes: the same mail delivered to N recipients shares it.

### Gaps
- Not explicitly confirmed from a Microsoft source that the Message-ID header is unchanged by a Graph move. Strongly implied by "creates a new copy" of the same item plus the draft-only update rule.
- Not checked: whether immutable IDs survive a move into Deleted Items and back (it is the same mailbox, so the doc implies yes), or the behavior of moves to and from the Online Archive.

## 6. Phishing simulations: advanced delivery policy for non-Microsoft simulations

### Takeaway
Customers who run third-party phishing simulations configure the Defender "Advanced delivery" policy:
- at least one sending domain (the MAIL FROM/5321 domain or the DKIM d= domain), up to 50;
- at least one sending IP, up to 10 IPv4 entries in the portal, with IPv6 only through PowerShell;
- optionally up to 30 "simulation URLs to allow", for non-email simulations only.

A message needs a match on at least one domain and one IP. HISN should read the same signals, or its own allowlist, so it does not quarantine simulation mail. That is a HISN-side design issue: the Microsoft policy only stops Microsoft filtering, not third-party Graph-based tools.

### Cited Findings
- Required values: "at least one Domain" (5321.MailFrom domain or vendor DKIM domain, Punycode for IDN) and "at least one Sending IP". "There must be a match on at least one Domain and one Sending IP, but no association between values is maintained." Portal limits: 50 domains, 10 IPs (single, range or CIDR), 30 URLs. IPv6 is PowerShell only. Page updated 2026-12-05. — [Advanced delivery policy](https://learn.microsoft.com/en-us/defender-office-365/advanced-delivery-policy-configure)
- Effects on matching messages:
  - EOP/MDO filters take no action.
  - ZAP for spam and phish takes no action.
  - Safe Links wraps URLs but does not block or detonate them.
  - Safe Attachments does not detonate attachments.
  - Default alerts and AIR are not triggered.
  - Messages reported with the built-in Report button do not generate alerts.
  - Messages carry the "Phishing simulation" system override, which is visible in Explorer, the email entity page and Advanced Hunting (`OrgLevelPolicy` in EmailEvents).

  — [Advanced delivery policy](https://learn.microsoft.com/en-us/defender-office-365/advanced-delivery-policy-configure)
- Caveats:
  - If the MX record is not Microsoft 365, the IP in `Authentication-Results` must match, which may need Enhanced Filtering for Connectors.
  - Direct-injection mail (bypassing transport) is not covered.
  - Same-organization simulations (`DIR:INT`) are unsupported, especially through hybrid Exchange gateways.
  - Do not add simulation URLs to Safe Links "do not rewrite".

  — [Advanced delivery policy](https://learn.microsoft.com/en-us/defender-office-365/advanced-delivery-policy-configure)
- PowerShell:
  - `New-PhishSimOverridePolicy -Name PhishSimOverridePolicy`
  - `New-ExoPhishSimOverrideRule -Policy PhishSimOverridePolicy -Domains ... -SenderIpRanges ...`
  - URLs: `New-TenantAllowBlockListItems -Allow -ListType Url -ListSubType AdvancedDelivery`.

  SecOps mailboxes use `New-SecOpsOverridePolicy`/`New-ExoSecOpsOverrideRule`. Required roles:
  - Write: Security Administrator in Email & collaboration RBAC plus Organization Management in Exchange Online, or the Defender XDR Unified RBAC "Core Security settings (manage)" permission.
  - Read: Security Reader or Global Reader.

  — [Advanced delivery policy](https://learn.microsoft.com/en-us/defender-office-365/advanced-delivery-policy-configure)

### Inferences
- HISN should offer its own "phishing simulation allowlist" with the same shape (sending domains plus sending IPs, matched as any-domain AND any-IP). Optionally, it could read the customer's `Get-ExoPhishSimOverrideRule` output during onboarding. That needs Exchange admin PowerShell access; no Graph API for this policy was found. Without this, HISN would quarantine or block simulation mail that Microsoft deliberately let through and break the customer's awareness program.
- From Graph alone, HISN can check `Authentication-Results` and the `X-MS-Exchange-Organization-*` headers through `internetMessageHeaders` (needs `Mail.Read`) to match the sending IP and the MAIL FROM or DKIM domain.

### Gaps
- License tier: the fetched page did not state "Applies to" tiers explicitly. Its tip promotes the MDO Plan 2 trial, and it describes Safe Links and Safe Attachments behavior as "in Defender for Office 365", but the advanced delivery policy itself appears to apply to all Exchange Online organizations (EOP). Not confirmed from the fetched text; verify on the page's "Applies to" banner.
- No Graph API for reading the advanced delivery policy was found.

## 7. Report-message add-in and user reported settings with a third-party destination

### Takeaway
In Defender "User reported settings", admins choose the built-in Outlook Report button or "Use a non-Microsoft add-in button". Reports go to "Microsoft and my reporting mailbox", "My reporting mailbox only" or (built-in only) "Microsoft only". The reporting mailbox must be an Exchange Online mailbox in the tenant. External mailboxes and distribution groups are not allowed. A third-party SaaS like HISN therefore consumes reports by reading that in-tenant mailbox through Graph, which means it must be in HISN's mailbox scope.

### Cited Findings
- Works with "The built-in Report button in Outlook" and "Supported non-Microsoft reporting tools". For the built-in button the destination can be Microsoft and the reporting mailbox, the reporting mailbox only, or Microsoft only. For a non-Microsoft add-in it can be Microsoft and the reporting mailbox, or the reporting mailbox only. "Distribution groups and routing to an external or on-premises mailbox aren't allowed." GCC, GCC High and DoD support "My reporting mailbox only" only. Page updated 2026-12-08. — [User reported settings](https://learn.microsoft.com/en-us/defender-office-365/submissions-user-reported-messages-custom-mailbox)
- Reporting mailbox prerequisites:
  - Configure it as a SecOps mailbox in the advanced delivery policy, so reports are not filtered and do not trigger phishing-simulation training assignments.
  - Exclude it from DLP.

  — [User reported settings](https://learn.microsoft.com/en-us/defender-office-365/submissions-user-reported-messages-custom-mailbox)
- Submission format for non-Microsoft tools:
  - The original message must be an unmodified, uncompressed .EML or .MSG attachment, not forwarded. Messages with multiple attached messages are discarded.
  - Required headers: `X-Microsoft-Antispam-Message-Info`, `Message-Id`, `X-Ms-Exchange-Organization-Network-Message-Id`, `X-Ms-Exchange-Crosstenant-Id` (the tenant ID).
  - For the Phishing Triage Agent, the subject must be prefixed `Phishing:` or `3|`.

  — [User reported settings](https://learn.microsoft.com/en-us/defender-office-365/submissions-user-reported-messages-custom-mailbox)
- Phishing Triage Agent integration with non-Microsoft reporting tools requires MDO Plan 2 plus Security Copilot capacity (SCUs). Do not run both the Microsoft and non-Microsoft buttons at once. AIR-based result emails need MDO Plan 2. — [User reported settings](https://learn.microsoft.com/en-us/defender-office-365/submissions-user-reported-messages-custom-mailbox)

### Inferences
- Lowest-effort HISN integration: tell customers to keep Microsoft's built-in Report button, set "My reporting mailbox only" or "Microsoft and my reporting mailbox" to a tenant mailbox (for example `hisn-reports@customer`), make it a SecOps mailbox, and include it in HISN's scope. HISN then subscribes to that mailbox and parses the attached .EML/.MSG.
- A HISN-branded Outlook add-in would be a separate project (Office add-in manifest, centralized deployment). It must follow the submission format above to show up in Defender's User reported tab.

### Gaps
- The exact format Microsoft's built-in button uses when delivering to the reporting mailbox (attachment type, subject prefix) was not extracted.
- The add-in deployment requirements for a non-Microsoft button were not researched.

## 8. Publisher verification and Microsoft 365 App Compliance expectations

### Takeaway
Publisher verification is free and effectively mandatory for a multi-tenant app requesting mail permissions. It needs a verified Microsoft AI Cloud Partner Program (CPP) Partner Global Account and a custom (non-onmicrosoft.com) publisher domain. It gives the blue "verified" badge in consent prompts. Microsoft 365 Certification is optional but "especially recommended for apps that handle sensitive data... or interact with Microsoft Graph". Microsoft says certification "may be required for apps to be enabled within a Microsoft tenant" in some cases. It involves a yearly independent audit through Claranet that includes penetration testing.

### Cited Findings
- Requirements for publisher verification:
  - A Partner One ID of a verified CPP account, which must be the Partner Global Account (location IDs are not accepted).
  - The app is registered with a work or school account, in a tenant associated with the PGA.
  - The publisher domain is set, matches the CPP verification email domain or a DNS-verified custom domain, and is not `*.onmicrosoft.com`.
  - The initiator holds the Application Administrator or Cloud Application Administrator role, plus CPP Partner Admin or Account Admin, and signs in with MFA.
  - No cost and no license.
  - Not supported in national clouds.

  Page updated 2026-12-05. — [Publisher verification overview](https://learn.microsoft.com/en-us/entra/identity-platform/publisher-verification-overview)
- "Beginning November 2020, if risk-based step-up consent is enabled, users can't consent to most newly registered multitenant apps that aren't publisher verified" when the apps request more than basic sign-in and profile. Admins can build user-consent policies around verification status. — [Publisher verification overview](https://learn.microsoft.com/en-us/entra/identity-platform/publisher-verification-overview)
- The App Compliance Program has three paths:
  - **Publisher Attestation:** self-assessment, "most... in one hour or less".
  - **ACAT:** automated evidence in Azure, for apps on Azure, AWS or hybrid.
  - **Microsoft 365 Certification:** "yearly independent audit that includes penetration testing", with controls based on SOC 2, PCI DSS and ISO 27001; the ISV contracts with Claranet Limited.

  Certified and attested apps get badges and consent-prompt signals. "In some cases, certification may be required for apps to be enabled within a Microsoft tenant." Page updated 2026-08-05. — [Microsoft 365 App Compliance Program overview](https://learn.microsoft.com/en-us/microsoft-365-app-certification/overview)
- Publisher verification "is the first step" toward Attestation and Certification. Developers who meet the criteria for those programs should complete publisher verification. — [Publisher verification overview](https://learn.microsoft.com/en-us/entra/identity-platform/publisher-verification-overview)

### Inferences
- HISN roadmap:
  1. Publisher verification before the first external tenant. Mail.Read and Mail.ReadWrite require admin consent anyway, but enterprise admins and consent policies increasingly screen out unverified publishers.
  2. Publisher Attestation, which is cheap and fast.
  3. M365 Certification once targeting enterprise or regulated customers. This is the strongest signal for an app holding tenant-wide `Mail.ReadWrite`.
- An AppSource/Partner Center listing is likely needed to pursue Attestation or Certification (they target apps "published in Partner Center"). Confirm this with the certification docs.

### Gaps
- No Microsoft statement was found that Microsoft 365 Certification is mandatory for apps requesting `Mail.ReadWrite`; only "may be required" in some cases.
- Claranet audit pricing was not researched.
- It is unclear whether Microsoft's 2025–2026 "verified app"/consent-policy defaults (for example, Microsoft-managed consent policies) block admin consent to unverified apps. Not researched.
