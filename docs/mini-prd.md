# Mini PRD — LeadPilot AI

## Problem and objective

A small technology-services company receives potential customer enquiries from Instagram and its website. Manual triage is inconsistent and delays responses. LeadPilot automates basic qualification, deduplication, CRM tracking and initial follow-up. It is designed as a prototype for a team that wants fast responses without handing pricing, commitments or sensitive interactions to an autonomous model.

## Users and jobs to be done

| User | Need |
|---|---|
| Prospective customer | Understand next steps; provide a few qualification details without repeating information |
| Sales representative | Find promising leads and accept consultation handovers with the reason and history visible |
| Business owner | See why leads are scored and ensure follow-up does not annoy opted-out contacts |
| Workflow operator | Diagnose failed extraction, CRM or delivery and replay safely without creating duplicate actions |

## Scope

**Automated:** receive synthetic website and Instagram-style webhook events; normalize; check safety and opted-out status; extract supported facts; merge lead identity and history; compute score; choose an approved follow-up template; ask up to two clarification questions; record simulated booking/nurture/handover and error events. Retry malformed responses and temporarily unavailable providers.

**Human-led:** complaints, legal or abusive messages, explicit requests for a person, low confidence, conflicting contact identities, unreachable leads, provider failure, actual consultation availability, final pricing, negotiation, closing and manual recovery. The prototype never creates real meeting invitations, messages or charges. A salesperson reviews `Handed Over` leads and uses the history to respond outside the prototype.

**Out of scope:** production-grade contact verification, Meta Business API approval, live messaging, Google Calendar/Teams integration, automated billing, guaranteed calendar availability, enterprise permissions and high-throughput processing.

## User journey and acceptance criteria

1. A new enquiry returns one structured lead result with a source, contact, score, reason, confidence, owner and valid status. A duplicate submission with the same verified identity reuses the same CRM lead. Replayed event IDs have no extra action.
2. The lead contains evidence-backed qualification; absent critical fields are left unknown. Ask one question at a time up to two, then use conservative scoring after a simulated timeout. Hot results return a consultation preference message and the reply creates a simulated consultation record.
3. A Warm request receives clarification or follow-up; clearly Cold requests are parked. An adversarial message cannot set its own score. A sensitive request routes to a person; opt-out suppresses further automated messages.
4. An unavailable model triggers bounded retries, response repair and ultimately human handover rather than fabricated output. SQL and delivery failures surface to the error queue; a CRM outage also retains diagnosis in restricted n8n execution history. The user can replay with the same event ID after recovery.

## Success metrics and evaluation

| Metric | Definition | Pilot target / intent |
|---|---|---|
| Speed-to-lead | Time from webhook to returned action or handover | Track per-case latency; median under 10 seconds on a healthy provider |
| Hot-lead recall | Correctly identified labelled Hot ÷ all labelled Hot | Aim ≥ 85%; investigate false negatives before deployment |
| Route correctness | Expected route matches actual route | Aim ≥ 85% on synthetic dataset |
| Duplicate correctness | Same-person and repeated-event cases pass identity/action checks | Aim 100% for defined stable identities |
| Extraction accuracy | Expected labelled fields match extracted evidence-backed fields | Report field-level accuracy, do not assume complete accuracy |
| Handover acceptance | Human-confirmed handovers ÷ all created handovers | Future pilot metric, not measurable with simulated users |
| Cost per lead | Reported API tokens × published rates | Measure actual/free-tier or estimated paid cost and disclose exclusions |

Targets are product goals, not achieved claims. Use the repeatable synthetic evaluation report for actual measurements.

## Risks and mitigation

- **Incorrect qualification or urgency:** evidence checks, prompt versions, conservative tiers and review lane, measured Hot recall.
- **Prompt injection and sensitive content:** treat messages as data, deterministic safety checks, model has no action privileges, templates rather than free-form promises.
- **Privacy and consent:** synthetic-only demo, data minimization, masked app logs, restricted SQL access, explicit opt-out; real deployment requires retention policy and consent review. Platform execution logs require access/retention controls.
- **Outage, repeated event or delivery failure:** retries and validation, conservative human handover, transactional deduplication, limited messages, error queue and safe replay; no real message sent during simulation.
