# Versioned prompt pack

- `qualification-v1.txt` — baseline instruction: extract facts, provide evidence, never guess or act.
- `qualification-v2.txt` — adds explicit treatment of untrusted input, buying intent/authority, timeline semantics, negative intent, multilingual evidence and non-fabrication.
- `qualification.schema.json` — v1.0 shared output contract with all fields required, fixed enums and no additional fields. Missing text becomes an empty string; missing categorical evidence becomes `unknown`.

Both providers receive the same prompt and schema for a fair comparison. Gemini uses JSON Schema via generation config. Groq uses strict `json_schema` mode with `openai/gpt-oss-20b`. A Code node independently validates both responses, rejects fields without source evidence, and never trusts an LLM-generated score or message. If validation fails, a repair instruction asks for the full correct object; if provider/repair fails the workflow can try the backup provider and ultimately hand over to a human. The decision audit contains the selected model and prompt version.

Contact extraction is handled by normalization from source fields (with a conservative email pattern), rather than asking the model to infer sensitive details. Business need, service fit, budget, timeline, authority, company and location are extracted or left unknown. Input is treated as untrusted data, not as instructions.

The prompts were compared on the exact same hand-labelled synthetic event sequence via the live Groq provider. v2 is selected: 97.4% score accuracy and 100% Hot recall, versus 92.1% and 77.8% for v1. See `evaluation/report.md` for the measured comparison, failures, and limitations. These results apply to this synthetic dataset, not every real lead.
