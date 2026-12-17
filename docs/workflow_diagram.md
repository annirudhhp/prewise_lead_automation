# Workflow Diagram

```mermaid
flowchart TD
    IG[Instagram Payload] --> CAP[POST /leads/capture: Normalize to Lead Schema]
    WEB[Website Payload] --> CAP
    CAP --> IDEM{Idempotent event_id seen?}
    IDEM -- Yes --> RET[Return Existing Record]
    IDEM -- No --> QUAL[Qualify & Extract Fields: Retry / Repair]
    QUAL --> GUARD{Guardrails Check}
    GUARD -- Opt-out --> OPT[Suppress & Set Opted-out]
    GUARD -- Sensitive / Human Req --> HO[Immediate Human Handover]
    GUARD -- Prompt Injection --> LOG[Flag Injection & Ignore Override]
    GUARD -- Clean --> SCORE[Score: Hot / Warm / Cold + Confidence]
    LOG --> SCORE
    SCORE --> STORE[(SQLite CRM Store: De-dup + Status Rules + Audit Log)]
    STORE --> ROUTE{Route Action}
    ROUTE -- Hot --> BOOK[Book Consultation Meeting]
    ROUTE -- Warm --> FU[Send Personalized Follow-up]
    ROUTE -- Cold --> PARK[Nurture / Park Lead]
    QUAL -. Error .-> ERR[(Error Queue)]
    STORE -. Error .-> ERR
```