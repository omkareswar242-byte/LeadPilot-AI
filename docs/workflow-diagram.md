# Workflow diagram

```mermaid
flowchart TD
  subgraph Capture
    IG[Instagram-style payload] --> W[Authenticated POST webhook]
    WEB[Website form payload] --> W
    W --> N[Normalize contact, source, event ID and message]
    N --> Q{Valid payload?}
    Q -->|No| BAD[HTTP 400]
    Q -->|Yes| C[(Supabase capture RPC)]
  end
  C --> OK{CRM available?}
  OK -->|No, after retries| ER[Error queue / execution history]
  OK -->|Yes| D{Duplicate event?}
  D -->|Yes| OLD[Return previous result; no new action]
  D -->|New| SAFE{Safety bypass or continuation?}
  SAFE -->|Opt-out, sensitive, injection, existing handover, slot reply, timeout| B[Skip model / use stored evidence]
  SAFE -->|Normal| MODE{Provider mode}
  MODE -->|auto| GEM[Gemini fact extraction]
  GEM --> GV{Schema and evidence valid?}
  GV -->|No| GREP[Repair and retry]
  GREP --> GRV{Valid retry?}
  GRV -->|No| GROQ[Groq strict schema extraction]
  MODE -->|groq| GROQ
  GROQ --> GQV{Schema and evidence valid?}
  GQV -->|No| GQR[Repair and retry; fallback error if exhausted]
  GV -->|Yes| SCORE[Deterministic scoring and routing]
  GRV -->|Yes| SCORE
  GQV -->|Yes| SCORE
  GQR --> SCORE
  B --> SCORE
  SCORE --> HOT[Hot: invite or simulated booking choice]
  SCORE --> WARM[Warm: clarify or approved follow-up]
  SCORE --> COLD[Cold: park]
  SCORE --> HUMAN[Low-confidence / sensitive: human handover]
  SCORE --> OPT[Opt-out: suppress messages]
  HOT & WARM & COLD & HUMAN & OPT --> FIN[(Supabase finish RPC)]
  FIN --> CHECK{Status allowed, message limit and opt-out rechecked}
  CHECK --> LOG[(Update lead, event, audit, action and consultation)]
  LOG --> RES[HTTP result for simulator]
  FIN -->|After failed retries| ER
  ER --> FAIL[HTTP 503; retry same event ID]
```

**Human boundary:** the model only extracts grounded data; JavaScript controls the decision. The CRM assigns `Human` ownership for review/opt-out. A simulated delivery failure is logged, not marked sent. No action is sent outside the demo. When the CRM is unreachable the execution history is the fallback diagnostic because it is impossible to persist an error in the unavailable CRM itself.
