# LeadPilot AI

An agentic lead-automation assignment for a small technology-services business. LeadPilot captures website and Instagram-style enquiries, extracts evidence with an LLM, stores a deduplicated CRM record, scores the lead, routes a simulated action or human handover, and records decisions. It is a take-home prototype, not a production CRM.

## Architecture

```mermaid
flowchart LR
  IG[Instagram-style webhook] --> N[Normalize and guardrails]
  Web[Website webhook] --> N
  N --> C[(Supabase: capture and deduplicate)]
  C --> E{Repeated event or safety case?}
  E -->|Duplicate| R[Return existing result]
  E -->|Normal| L[Groq extraction]
  L --> V{Schema and evidence valid?}
  V -->|Retry / repair| L
  V -->|Valid or exhausted| S[Rule-based scoring and confidence]
  E -->|Safety / no AI required| S
  S --> A[Route and enforce status]
  A --> Hot[Hot: consultation conversation]
  A --> Warm[Warm: follow-up or clarification]
  A --> Cold[Cold: park]
  A --> Human[Human review / opt-out]
  A --> Logs[(CRM, audit, action log and error queue)]
```

The full diagram, including error branches, is in [docs/workflow-diagram.md](docs/workflow-diagram.md).

## Why this stack?

- **n8n:** visual orchestration, webhook handling, HTTP calls, branching and retries; clear enough to present in a walkthrough.
- **Groq GPT-OSS 20B:** strict schema extraction, rapid responses, and the model used for both measured prompt variants. Gemini was tried earlier but returned HTTP 503 during testing; the final workflow uses Groq only, with bounded retry/repair and human handover on failure.
- **Supabase PostgreSQL:** SQL database with transactional RPC functions, unique event/identity keys, role-restricted access, and a visible CRM table editor.
- **JavaScript Code nodes:** deterministic validation, scoring and routing. The LLM never controls status, score or outbound message content.
- **Python:** standard-library repeatable evaluation; Flask provides the optional dashboard's lightweight server-side API proxy.

## Project files

| File | Purpose |
|---|---|
| `workflows/leadpilot-resilient.json` | Importable Groq-only workflow; no credentials or pinned executions |
| `database/schema.sql` | Tables, status rules, transactional RPCs, RLS and role grants |
| `src/normalize.js`, `src/decision.js` | Core logic; included in the generated n8n code nodes |
| `src/build-workflow.js` | Rebuild the workflow export from the source and prompts |
| `prompts/` | Versioned prompts, JSON Schema and notes |
| `evaluation/dataset.py`, `evaluation/run.py` | Hand-labelled synthetic cases and live evaluation harness |
| `evaluation/results.json`, `evaluation/report.md` | Actual evaluation outputs, generated only after running the harness |
| `app.py`, `dashboard.html`, `static/`, `requirements.txt` | Flask CRM workspace, capture simulator, lead details, activity and actual evaluation analytics |
| `docs/` | Architecture, rubric, mini PRD, reflection and demo guide |

## Setup from scratch

1. Create a Supabase project. Open **SQL Editor**, run the whole `database/schema.sql`, and verify seven tables appear in Table Editor. This schema is intended for a dedicated synthetic-data project. Its RPCs need explicit `service_role` grants; row-level security is enabled and anonymous/authenticated roles are not given RPC access.
2. Create an n8n account or use a self-hosted instance. In a *new* workflow, import `workflows/leadpilot-resilient.json`.
3. Open **Project Settings**. Set `supabase_url` to your project URL (`https://PROJECT_REF.supabase.co`), keep `groq_model` as `openai/gpt-oss-20b` (the model used for evaluation). Keep **Include Other Input Fields** enabled.
4. Configure credentials inside n8n; never place their values in nodes, Git, sample payloads or screenshots:

   | Credential type | Fields | Nodes |
   |---|---|---|
   | Header Auth (webhook) | `X-LeadPilot-Key`: your unique random secret | Capture Webhook |
   | Custom Auth (Supabase) | JSON: `{"headers":{"apikey":"YOUR_SUPABASE_SECRET_KEY"}}` | Store Capture and Deduplicate, Save Decision and Log Action, Record Error Queue |
   | Header Auth (Groq) | `Authorization`: `Bearer YOUR_GROQ_API_KEY` | Groq Qualification, Retry Groq Qualification |

   Use the new Supabase server-side secret key (`sb_secret_...`) with the `apikey` header. Restrict credentials to their service domains where possible. The webhook secret must not be the Groq key. Do not enable public/anonymous CRM writes.
5. Publish the new workflow (unpublish any previous workflow using the same path first). Open Capture Webhook and copy the **production URL**, ending `/webhook/leadpilot-v2`. Use the test URL only while the editor is listening for a test event. Unpin any test execution before exporting or publishing.

### Test a website lead

Use synthetic contacts only. With PowerShell, keep the webhook secret in an environment variable or use a hidden prompt (see the demo script), not a committed file.

```powershell
$url = 'https://YOUR_N8N_INSTANCE/webhook/leadpilot-v2'
$body = @{
  source = 'website'
  event_id = "demo-$([guid]::NewGuid())"
  form = @{
    email = 'buyer@example.test'
    message = 'I am the founder. We need an AI chatbot in 2 weeks. Budget Rs 50000.'
  }
} | ConvertTo-Json -Depth 5
Invoke-RestMethod -Uri $url -Method POST -Headers @{'X-LeadPilot-Key'=$env:LEADPILOT_WEBHOOK_KEY} -ContentType 'application/json' -Body $body
```

Instagram-style payload shape:

```json
{
  "source": "instagram",
  "event_id": "ig-001",
  "sender": {"id": "demo-ig-001", "email": "buyer@example.test"},
  "message": {"text": "I am interested in website development. Budget undecided."}
}
```

Resend the same `event_id` and source to test idempotency. Use the same normalized email or phone in a *different* event and source to test cross-channel deduplication. Select a booking preference with a new event for the same contact and `"slot_choice":"A"` or `"B"`; the app logs a simulated Google Meet consultation preference, never claims an actual meeting slot or sends an invite.

## How it works

1. Normalize the two request formats into one CRM record; extract contact from explicit form fields and email patterns, mask contact information in the AI message and audit input, and check opt-out, sensitive language and common injection patterns.
2. PostgreSQL atomically captures one event per `(source,event_id)`. Stable email, Indian phone and Instagram ID are identity keys. Multiple conflicting identities are sent to human review instead of silently merging unrelated customers.
3. Groq extracts business facts with a versioned prompt and JSON Schema. n8n validates the object, enum values and source evidence, repairs malformed output, and routes exhausted attempts to a human.
4. Deterministic scoring calculates weighted signals, confidence and approved message templates. Missing evidence remains unknown. The database enforces status transitions and rechecks opt-out and message count before logging an action.
5. A Hot lead gets a booking preference conversation; Warm gets clarification or follow-up; Cold is parked; a missing contact, uncertain result, complaint, opt-out and injection attempt are handled conservatively. Opted-out leads receive no messages. Existing handovers stay with a human.
6. Each event stores a masked input, qualification and scoring result, model/prompt metadata, state, owner, timestamps and activity/action histories. Unavailable providers or delivery simulation failures are logged in an error queue. CRM outages can prevent writing that queue, so n8n execution history retains the failed operation and the same event ID can be replayed safely after recovery.

## Assumptions and limitations

- The business offers websites, apps, software, chatbots and AI automation. Clearly unrelated requests or browsing are Cold. Unknown need alone is not a confirmed genuine enquiry.
- Budget is present if the customer explicitly supplies a commercial budget, regardless of amount; no minimum price was provided. Urgent is within 30 days or explicitly ASAP; the model must show evidence.
- Hot needs explicit service fit, buying intent, budget, urgency and authority. Low evidence and unreachable leads route to people. Confidence is a conservative heuristic, **not a calibrated probability**.
- Ask at most two questions per lead, one per clarification message. A no-reply/timeout is simulated with a `clarification_timeout` event and scored conservatively; no production scheduler is included. Max four automated messages per lead, with immediate suppression on opt-out.
- There is no Meta Business API or external email/WhatsApp delivery integration. Delivery, booking preferences and failed delivery are simulated and recorded in SQL. No real price quotes, availability, calendar invitations or promises are generated. For production, use an approved calendar and delivery API, a durable scheduled outbox, consent and verified contact identities.
- Pattern-based safety checks cover common examples, not every possible adversarial phrasing. Real personal data must not enter this demo. Application audit data is masked, but n8n platform execution logs can include raw input and HTTP headers; restrict access and retention, unpin records and never export real execution data or secrets.
- A lightweight PostgreSQL advisory lock serializes CRM RPCs for this demo; scale would require finer-grained concurrency and a durable queue. A processing event can be replayed after a failed or stale state; review ambiguous identity collisions manually.

## Testing and evaluation

**Measured result (38 synthetic events per variant, Groq GPT-OSS 20B):**

| Prompt | Score accuracy | Hot recall | Routing accuracy | Extraction checks | Duplicate correctness | Mean response latency |
|---|---:|---:|---:|---:|---:|---:|
| v1 | 92.1% | 77.8% | 92.1% | 95.4% | 100% | 2.06 s |
| **v2 (selected)** | **97.4%** | **100%** | **94.7%** | **95.4%** | **100%** | **2.06 s** |

The [evaluation report](evaluation/report.md) contains the measured confusion matrices, class metrics, cost estimate, and failure analysis. Results are synthetic-event measurements, not production guarantees. They were measured with the earlier workflow configured for direct Groq; the final workflow removes the unused Gemini branch while retaining the same Groq extraction and scoring logic. Re-run the harness on the final published workflow to verify it independently.

Run local logic checks (Node.js, no packages):

```sh
node tests/test-core.js
```

Run the real published workflow on two prompt variants using Python 3. The dataset contains 38 hand-labelled events including duplicates, adversarial/sensitive cases, noisy multilingual inputs and conversation follow-ups.

```powershell
# Set the secret securely in your session or let run.py prompt for it.
python evaluation/run.py --url "https://YOUR_N8N_INSTANCE/webhook/leadpilot-v2" --delay 8 --input-price 0 --output-price 0
```

Use zero prices only when testing on a verified free tier; otherwise supply the provider's input/output USD per million tokens. The estimate uses reported usage; failed requests with unreported tokens and hosting fees are excluded. Tests produce `evaluation/results.json` and `evaluation/report.md` with score accuracy, confusion matrix, precision/recall, extraction checks, routing correctness, duplicate handling, latency and cost. Report service failures as failures, and compare the two variants on the same provider/dataset before selecting a prompt. Do not claim 100% or fabricate unmeasured results.

## Required documents

- [Workflow diagram](docs/workflow-diagram.md)
- [Prompt pack and schema](prompts/README.md)
- [Scoring rubric](docs/scoring-rubric.md)
- [Mini PRD](docs/mini-prd.md)
- [Reflection](docs/reflection.md)
- [Demo recording guide](docs/demo-script.md)
- [Final live smoke verification](docs/final-verification.md)

## Optional local CRM workspace

For a 3–5 minute demo, start the Flask simulator from the project directory with the same production webhook and private key as the evaluation. The server prompts for missing values; it never exposes the key to client-side JavaScript.

```powershell
$env:LEADPILOT_WEBHOOK_URL = 'https://YOUR_N8N_INSTANCE/webhook/leadpilot-v2'
# Optional: read-only dashboard access to persisted synthetic CRM records
$env:SUPABASE_URL = 'https://YOUR_PROJECT_REF.supabase.co'
python -m pip install -r requirements.txt
python app.py
```

Open `http://127.0.0.1:8787` in your browser. Overview, All leads, Human review and Activity show persisted records when the optional CRM connection is configured (up to the latest 250 leads and 100 entries per log). New enquiry includes Hot, Warm, Cold and injection examples, a simulated A/B booking preference and event replay. Evaluation displays measured aggregate results from the committed JSON report. Without Supabase credentials, the workspace shows current-session results only, and the live n8n workflow still persists leads normally. CRM routes fetch data only, mask contact details, and do not return raw audit payloads. The Supabase secret is a privileged server credential; the app must stay on localhost with synthetic data, never exposed to the public internet. A production read-only role and authentication would be needed for deployment.

## Public Render deployment

The hosted URL is a limited, live synthetic demo instead of an unrestricted public CRM. It displays the measured evaluation results and browser-session lead records. Use the four quick-demo scenarios (Hot, Warm, Cold, Injection); Hot booking preferences and exact event replay work too. The n8n workflow still writes to Supabase. The public app does not read existing CRM data, accept arbitrary/custom messages, reuse submitted contacts, or receive the Groq/Supabase secrets. Custom enquiries and the full CRM are available in the local app.

1. Create a Render Web Service from this public GitHub repository, branch `main`, with Python runtime and Free instance for the assessment demo.
2. Build command: `pip install -r requirements.txt`
3. Start command: `gunicorn --bind 0.0.0.0:$PORT --workers 1 --threads 4 --timeout 180 'app:create_render_app()'`
4. Enter these server-side environment variables in Render (not in GitHub or client code):

   | Name | Value |
   |---|---|
   | `LEADPILOT_WEBHOOK_URL` | Your published HTTPS n8n webhook |
   | `LEADPILOT_WEBHOOK_KEY` | Your existing private webhook header value |

5. Health check path: `/healthz`. Deploy, open the HTTPS `onrender.com` URL, and test one synthetic enquiry.

Render supplies `RENDER_EXTERNAL_HOSTNAME`. Optionally configure a random `DEMO_SESSION_SECRET` to maintain signing across restarts; otherwise the app generates one at startup. A signed browser session namespaces the supplied preset's synthetic event and contact IDs. The server reconstructs the approved payload, rejects cross-origin POST requests, and limits requests to 12 per browser session and 60 across the application per hour. Rate limits are in-memory and reset on server restart; this deliberately uses one Gunicorn worker. Free instances may cold-start, and n8n/Groq quotas still apply. This is not a production deployment; use a persistent rate limiter, authenticated users, separate CRM tenant, and a read-only scoped database role before exposing additional capabilities.

## AI assistance disclosure

ChatGPT assisted with drafting the workflow, SQL, prompt variants, JavaScript validation/scoring, the evaluation harness, documentation, CRM dashboard and debugging. I imported the workflow, configured the credentials and database, executed live tests, inspected errors, and reviewed the design for the walkthrough. The implementation is intentionally small and understandable, and all evaluation results must come from real executions. The initial Supabase role permissions and model availability issues were identified through live testing and corrected/mitigated.
