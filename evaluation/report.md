# LeadPilot AI — Evaluation Results

Run date: 2026-12-17T17:02:23.134687+00:00

Synthetic dataset: 38 labelled events. Categories: clearly hot: 6, clearly warm: 6, clearly cold: 6, ambiguous/incomplete: 5, duplicates/repeats: 3, adversarial/sensitive: 6, noisy/multilingual: 4, conversation: 2.

| Variant | Score accuracy | Hot recall | Route accuracy | Extraction accuracy | Duplicate correctness | Mean latency | Mean estimated cost |
|---|---:|---:|---:|---:|---:|---:|---:|
| v1 | 92.1% | 77.8% | 92.1% | 95.4% | 100.0% | 2.06s | $0.000000 |
| v2 | 97.4% | 100.0% | 94.7% | 95.4% | 100.0% | 2.06s | $0.000000 |

## v1

| Actual label \ predicted | Hot | Warm | Cold | Error |
|---|---:|---:|---:|---:|
| Hot | 7 | 2 | 0 | 0 |
| Warm | 0 | 12 | 0 | 0 |
| Cold | 0 | 1 | 16 | 0 |

| Class | Precision | Recall | Support |
|---|---:|---:|---:|
| Hot | 100.0% | 77.8% | 9 |
| Warm | 80.0% | 100.0% | 12 |
| Cold | 100.0% | 94.1% | 17 |

### Mismatches (inspect before drawing conclusions)
- H01: score Hot → Warm; route ['booking_invite'] → warm_followup; review extracted evidence
- W03: score Warm → Warm; route ['warm_followup'] → clarify; review extracted evidence
- A03: score Cold → Warm; route ['clarify', 'human_review'] → clarify; review extracted evidence
- B01: score Hot → Warm; route ['booking_confirmed'] → warm_followup; review extracted evidence

## v2

| Actual label \ predicted | Hot | Warm | Cold | Error |
|---|---:|---:|---:|---:|
| Hot | 9 | 0 | 0 | 0 |
| Warm | 0 | 12 | 0 | 0 |
| Cold | 0 | 1 | 16 | 0 |

| Class | Precision | Recall | Support |
|---|---:|---:|---:|
| Hot | 100.0% | 100.0% | 9 |
| Warm | 92.3% | 100.0% | 12 |
| Cold | 100.0% | 94.1% | 17 |

### Mismatches (inspect before drawing conclusions)
- C04: score Cold → Cold; route ['park'] → clarify; review extracted evidence
- C05: score Cold → Cold; route ['park'] → clarify; review extracted evidence
- A03: score Cold → Warm; route ['clarify', 'human_review'] → clarify; review extracted evidence

## Interpretation and next steps
### Selected prompt: v2

Both variants ran against the same 38 manually labelled synthetic events through the **published n8n workflow using Groq `openai/gpt-oss-20b` in direct-provider mode**. v2 classified 37/38 events correctly versus 35/38 for v1, and improved Hot recall from 7/9 to 9/9 while keeping Hot precision at 9/9. It improved routing from 35/38 to 36/38 and retained 95.4% field-check accuracy. We chose v2 because Hot-lead capture is the assignment's priority. This is measured on a small synthetic evaluation, including dependent conversation events; it is not a production accuracy estimate.

### Failure analysis and changes

| Case | What actually happened | Interpretation / change |
|---|---|---|
| H01 (v1) | Warm, 85 points; decision-maker unknown despite the explicit `owner` phrase | v1 missed buyer authority. v2 strengthens the owner/founder/authorized buyer rule and grounds it in the message. The same case was Hot under v2. |
| B01 (v1) | Warm follow-up instead of booking confirmation | A cascading conversation error from H01: without an earlier Hot booking invite, the slot reply could not close a booking. Under v2 the earlier Hot classification and booking completion were both correct. |
| W03 (v1) | Correct Warm score but extra clarification; timeline unknown, and “researching for the owner” misread as decision-maker | v2 distinguishes researchers from authorized buyers, and makes timing categories explicit. It correctly routed this case. |
| A03 (v1 and v2) | “App?” classified Warm instead of the gold Cold | Both variants inferred too much from a tiny phrase. Clarification was still the gold acceptable route, protecting a possible lead without booking it. A future change should require explicit purchase intent for extremely short messages, then re-run the same cases and new hold-out cases. |
| C04 and C05 (v2) | Correct Cold score, but clarification instead of parking a promotion and a job enquiry | Returned interest evidence was absent; our scoring refused to invent the negative intent, so it took the conservative clarification lane. A rule or prompt improvement should explicitly detect recruitment/promotional intent. No change was made after this measured run. |
| C03 and A04 (v2) | Individual extraction checks for service fit or buying interest failed; routes were correct | Evidence checks can leave fields unknown, which is safer than fabricating them. Review additional synthetic and multilingual examples before refining the extractor. |

The v2 prompt was designed before the evaluation and selected afterward. The proposed A03/C04/C05 improvements were **not** implemented or re-evaluated; no metrics are claimed for them. In a separate observed integration attempt, Gemini returned HTTP 503 and the workflow created a conservative human handover. This outage motivated adding Groq, not editing the evaluator to ignore failures.

### Latency and cost details

| Variant | Median response time | Reported input tokens | Reported output tokens | Paid-rate cost for 38 events | Paid-rate average per event |
|---|---:|---:|---:|---:|---:|
| v1 | 2.12 s | 14,419 | 21,252 | $0.010102 | $0.000266 |
| v2 | 2.14 s | 17,429 | 21,526 | $0.010712 | $0.000282 |

The generated zero-cost column uses the supplied free-tier assumption (not a billing invoice). For a planning estimate, reported tokens were multiplied by Groq's displayed GPT-OSS 20B rate of $0.17 per million input tokens and $0.36 per million output tokens ([Groq model pricing](https://console.groq.com/docs/models), checked 17 Dec 2026). Returned usage from repeated-event replays is not counted twice; skipped model calls have zero token cost. These estimates exclude unreported failed calls, n8n/Supabase hosting costs, and real messaging/calendar integrations.

**Measurement boundaries:** route correctness and extraction checks are counted against hand-authored labels, with an explicit list of acceptable routes on some ambiguous cases. Duplicate correctness is observed from returned lead IDs and message count; check SQL action rows for stronger verification. All data and actions are synthetic; no actual calendar invite or messaging delivery was tested.
