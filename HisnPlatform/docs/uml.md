# UML

Diagrams use Mermaid and render on GitHub.

## Use cases

```mermaid
flowchart LR
    visitor([Visitor])
    owner([Owner])
    analyst([Analyst])
    viewer([Viewer])

    subgraph HISN
        uc1[Sign up and sign in]
        uc2[Create company workspace]
        uc3[Prove domain ownership]
        uc4[Run checks and recheck]
        uc5[Assign and close findings]
        uc6[Connect read-only services]
        uc7[Review suspicious message]
        uc8[Export report]
        uc9[Manage subscription]
        uc10[View dashboard]
    end

    visitor --> uc1
    owner --> uc2
    owner --> uc3
    owner --> uc6
    owner --> uc9
    analyst --> uc4
    analyst --> uc5
    analyst --> uc7
    analyst --> uc8
    viewer --> uc10
    owner --> uc10
    analyst --> uc10
```

## Class diagram

```mermaid
classDiagram
    User "1" -- "0..*" Membership
    Organization "1" -- "1..*" Membership
    Organization "1" -- "0..*" Invitation
    Organization "1" -- "0..*" AuditEvent
    Organization "1" -- "0..*" Domain
    Domain "1" -- "0..*" CheckRun
    CheckRun "1" -- "0..*" Observation
    Organization "1" -- "0..*" Finding
    Finding "0..*" -- "0..1" User : assignee
    Finding "1" -- "0..*" FindingEvent
    Finding "1" -- "0..*" RiskException
    Finding "0..*" -- "1" Observation : latest evidence
    Organization "1" -- "0..*" ProviderConnection
    ProviderConnection "1" -- "0..*" ProviderSnapshot
    Organization "1" -- "0..*" ReviewCase
    ReviewCase "1" -- "0..*" ReviewEvent
    Organization "1" -- "0..*" Report
    Organization "1" -- "0..*" Notification
    Notification "1" -- "0..*" Delivery
    Membership "1" -- "0..1" NotificationPreference
    Organization "1" -- "0..1" Subscription : open
    Subscription "1" -- "0..*" PaymentRecord
    Organization "1" -- "0..*" CheckoutOrder
    Organization "1" -- "0..*" Job
    User "1" -- "0..1" StaffProfile
    StaffProfile "1" -- "0..*" StaffMembership : group + level
    User "1" -- "0..*" StaffTOTPDevice
    User "1" -- "0..*" RecoveryCode
    StaffInvitation "0..*" -- "0..1" User : accepted as
    StaffAuditEvent "0..*" -- "0..1" User : actor
    QueueItem "0..*" -- "0..1" User : assignee
    QueueItem "1" -- "0..*" QueueNote
    QueueItem "0..*" -- "0..1" Organization : grants view of
    Organization "1" -- "0..*" AIRequest : purpose

    class User {
        +username
        +email unique
        +email_verified_at
    }
    class Organization {
        +name
        +plan_code
        +is_demo
        +ai_opt_in
    }
    class Membership {
        +role owner|analyst|viewer
    }
    class Domain {
        +name
        +status pending|verified|lapsed
        +verification_token
        +verification_expires_at
        +monitoring_enabled
    }
    class CheckRun {
        +status
        +source live|fixture
        +score
        +coverage
    }
    class Observation {
        +control
        +result pass|fail|unknown|not_applicable
        +severity
        +observed JSON
        +source
    }
    class Finding {
        +fingerprint unique per workspace
        +severity
        +status open|assigned|awaiting|resolved|accepted
        +due_date
        +reopened_count
    }
    class ProviderConnection {
        +provider microsoft365|cloudflare
        +mode live|fixture
        +status
        +encrypted_credentials
    }
    class ReviewCase {
        +reference
        +verdict
        +signals JSON
        +status
        +outcome
    }
    class Report {
        +kind
        +language
        +snapshot JSON
    }
    class Subscription {
        +provider_id
        +plan_code
        +status
        +synthetic
    }
    class Job {
        +kind
        +status
        +attempts
        +run_after
    }
```

## Finding states

```mermaid
stateDiagram-v2
    [*] --> open : failing check
    open --> assigned : assign
    open --> awaiting : mark fixed
    assigned --> awaiting : mark fixed
    awaiting --> resolved : passing recheck
    awaiting --> awaiting : inconclusive recheck
    awaiting --> assigned : failing recheck
    open --> accepted : owner accepts risk
    assigned --> accepted : owner accepts risk
    accepted --> open : exception ends
    resolved --> open : regression
```

## Sequence: paid plan

```mermaid
sequenceDiagram
    actor Owner
    participant HISN
    participant Moyasar

    Owner->>HISN: Choose plan and agree to renewal terms
    HISN->>Moyasar: Create subscription (server-side amount)
    Moyasar-->>HISN: Subscription id
    HISN-->>Owner: Redirect to Moyasar checkout
    Owner->>Moyasar: Enter card on Moyasar
    Moyasar-->>Owner: Redirect back to HISN
    HISN->>Moyasar: GET subscription
    Moyasar-->>HISN: status active
    HISN-->>Owner: Plan unlocked
    Moyasar->>HISN: Webhook with secret token
    HISN->>Moyasar: GET payment and subscription again
```

## Sequence: prove, check, fix, verify

```mermaid
sequenceDiagram
    actor Owner
    participant HISN
    participant DNS
    actor Admin as Customer admin

    Owner->>HISN: Add domain
    HISN-->>Owner: TXT challenge (host, value, expiry)
    Owner->>DNS: Publish TXT record
    Owner->>HISN: Verify
    HISN->>DNS: Look up TXT
    DNS-->>HISN: Record found
    HISN-->>Owner: Domain verified
    Owner->>HISN: Run check
    HISN->>DNS: SPF, DMARC, DKIM, TLS, headers
    HISN-->>Owner: Findings with evidence
    Owner->>HISN: Assign DMARC finding
    Admin->>DNS: Publish DMARC policy
    Owner->>HISN: Recheck
    HISN->>DNS: Look up DMARC
    HISN-->>Owner: Finding resolved, report updated
```
