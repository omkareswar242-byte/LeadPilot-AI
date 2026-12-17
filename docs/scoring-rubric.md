# LeadPilot scoring rubric

**Purpose:** prioritize promising enquiries for a technology-services business without inventing prices, urgency or buyer authority. A higher score means stronger evidence of readiness, not guaranteed conversion.

| Signal | Weight | Evidence required |
|---|---:|---|
| Service fit and defined need | 30 | A relevant explicit website, software, app, chatbot or AI automation need |
| Budget | 20 | Explicit commercial budget or range, not guessed |
| Urgency | 20 | Explicit ASAP or within 30 days |
| Decision-maker | 15 | Explicit owner, founder, authorized buyer or decision-maker |
| Genuine buying interest | 10 | Explicit interest in purchasing a relevant service |
| Contact | 5 | Valid normalized email, phone or Instagram identity |
| **Total** | **100** | Sum of supported signals |

## Rules and routing

| Class | Definition | Action |
|---|---|---|
| Hot | Service fit, genuine interest, stated budget, urgency and decision-maker all supported; points ≥ 85 | Send a simulated Google Meet consultation preference question if reachable |
| Warm | Relevant service or genuine buying interest, but at least one Hot readiness signal missing | Clarify a critical gap or send an approved personalized follow-up |
| Cold | Explicit browsing, unrelated request, spam, job/learning enquiry or no confirmed service/buying intent | Park clear non-buyers; clarify or human-review incomplete leads rather than blindly contacting |

**Overrides independent of score:** any safety-sensitive case, suspected injection, identity conflict, model failure, existing human handover, low confidence or no usable contact goes to human review. Opt-out suppresses outbound messages regardless of score. A booking reply is accepted only for an existing Hot lead awaiting a choice. A message counter caps automated messages at four; two clarification questions maximum, one per message. No real booking availability is invented.

**Confidence:** 0.95 for a strongly evidenced Hot lead, 0.78 for Warm, 0.90 for a clearly Cold lead, 0.35 for ambiguous Cold, capped at 0.55 when unreachable. Safety/failure handover is 0.30. Opt-out confidence is 0.95 in detection rather than buying readiness. Below 0.65, an otherwise ambiguous lead is handed to people after clarification rules apply. These are transparent heuristics, not empirically calibrated probabilities.

**Why this fits:** readiness and urgency help a small team chase high-intent enquiries quickly. Conservatively placing missing budget/authority into Warm prevents unsupported Hot classifications, while the follow-up lane prevents promising leads from being lost. Evaluate Hot recall and review false negatives instead of simply maximizing overall accuracy.
