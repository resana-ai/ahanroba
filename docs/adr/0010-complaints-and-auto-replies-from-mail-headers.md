# 10. Spam complaints and auto-replies come from mail standards, not from AI

- Status: Accepted
- Date: 2026-10-08

## Context

Two inbound signals must be handled with certainty. A spam complaint must stop all mail to that person immediately. An out-of-office reply must not count as a reply that stops the sequence, and must not create a follow-up task. AI classification is probabilistic and may be unavailable.

## Decision

- Complaints arrive as ARF feedback reports (RFC 5965, `multipart/report; report-type=feedback-report`) on the feedback address. Core matches the original message, marks it `complained`, suppresses the email hash for the organisation and emits `core.contact.unsubscribed`. Ahanroba records an email opt-out for every record with that contact, stops their active sequences, marks the outbound message `complained`, and counts it in the sender's seven-day complaint rate, which suspends the sender above its threshold.
- Auto-replies are recognised from `Auto-Submitted` (RFC 3834) by Core and arrive with `kind: auto_reply`. Ahanroba classifies them as `auto_reply` without a model, keeps the person's sequence, and only asks the AI for the return date (`ooo_date_extractor`); a date in the past or more than 120 days ahead is ignored.
- Unsubscribe words in any reply always win over the model's class.

## Consequences

- Opt-outs and complaints never depend on AI availability.
- The sequence of a person on leave resumes after their return date instead of stopping or continuing blindly.
