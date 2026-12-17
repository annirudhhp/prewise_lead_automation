# Mini PRD: Agentic Lead Automation

## Users
- Sales / Account Executives: Handle qualified Hot leads and consultation bookings.
- SDR / Operations Team: Manage Warm follow-ups and review human handovers.
- Inbound Prospects: Get fast, relevant responses with opt-out support.

## Automated vs. Human Handover
- Automated: Payload normalization, field extraction, de-duplication, idempotency, scoring, routing, opt-out suppression.
- Human Handover: Complaints, legal/refund/abuse/human requests, and low-confidence leads (< 0.60).

## Success Metrics & Risks
- Metrics: Speed-to-lead (< 1s local), Hot-lead capture rate (100% recall), handover acceptance rate.
- Risks: Prompt injection, duplicate outreach, and over-messaging—mitigated via guardrails, canonical keys/event_ids, and opt-out checks.
