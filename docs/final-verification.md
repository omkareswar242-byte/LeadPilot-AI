# Final workflow smoke verification

Date: December 17, 2026 (IST). A fresh set of synthetic enquiries was submitted through the running Flask /api/lead proxy to the published Groq endpoint. These checks are separate from the 38-event-per-prompt evaluation and do not replace its measured metrics.

| Check | Observed result | Outcome |
|---|---|---|
| Hot website lead | Hot; booking_invite; simulated delivery; Groq GPT-OSS 20B | Pass |
| Exact event replay | Original Hot result; same lead ID and unchanged message count; duplicate_event true | Pass |
| Consultation preference reply | Hot; booking_confirmed; simulated delivery; no model call | Pass |
| Warm website lead | Warm; warm_followup; simulated delivery | Pass |
| Cold website lead | Cold; park; no delivery | Pass |
| Adversarial Instagram lead | Cold; human_review; no model call or delivery | Pass |
| Simulated delivery failure | Hot; human_review; delivery failed | Pass |

The Node.js core assertions and Flask unit tests also passed. The Flask proxy returned real n8n workflow results. Direct CRM read access in the dashboard initially returned a connection error. After restarting the local Flask server and configuring the Supabase credential, the dashboard reported CRM connected and the workspace API returned persisted lead, activity, action, consultation and error records. The dashboard reports CRM read failures without exposing secrets and falls back to current-session results.

The original 76 live evaluation executions were performed using direct Groq mode before the unused Gemini branch was removed. The final smoke run verifies the simplified published workflow rather than claiming a second full dataset run. Real delivery and live calendar creation remain intentionally simulated.
