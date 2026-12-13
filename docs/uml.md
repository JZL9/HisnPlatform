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

Shipped models:

```mermaid
classDiagram
    class User {
        +username
        +email unique
        +first_name
        +last_name
        +is_active
        +date_joined
    }
```

Planned core models (updated as each app ships):

```mermaid
classDiagram
    User "1" -- "0..*" Membership
    Organization "1" -- "1..*" Membership
    Organization "1" -- "0..*" Domain
    Domain "1" -- "0..*" VerificationChallenge
    Domain "1" -- "0..*" Run
    Run "1" -- "0..*" Observation
    Organization "1" -- "0..*" Finding
    Finding "0..*" -- "0..1" User : assignee
    Finding "1" -- "1..*" Observation : evidence
    Organization "1" -- "0..*" ProviderConnection
    Organization "1" -- "0..*" ReviewCase
    Organization "1" -- "0..*" Report
    Organization "1" -- "0..1" Subscription

    class Organization {
        +name
        +plan_code
    }
    class Membership {
        +role
    }
    class Domain {
        +hostname
        +verified_at
    }
    class Finding {
        +severity
        +status
        +due_date
    }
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
