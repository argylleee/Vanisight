# Vanisight Project Instructions (Addendum)

This file is a Vanisight design addendum, not a replacement for the challenge repository's official `AGENTS.md`. Always read and follow the official file first. Preserve its transcript logging conventions and challenge contract.

## Mission

Build **Vanisight**, an evidence-grounded agent for the *Ghost Data Still Exists* challenge. The system determines whether deletion was requested, resolves the subject's current and historical identifiers, reconstructs resource state at each request's `audit_at`, identifies residual data and resurrection paths, applies `dataset/deletion_rules.csv`, and creates the required ordered output.

## Priority order

1. Correct input/output contract and reproducible run.
2. Reliable parsing and evidence indexing for every supplied file type.
3. Correct identity resolution and anti-false-match behavior.
4. Temporal state reconstruction with no evidence leakage after `audit_at`.
5. Policy correctness, evidence references, and deterministic step order.
6. Regression evaluation and truthful reports.
7. Optional Streamlit UI only after the core output and evaluation are stable.

## Non-negotiable constraints

- Use only participant-facing data under `dataset/` for predictions. Never use organizer-only truth, hidden labels, generator internals, external answer keys, or case-specific hardcoding.
- The input is `dataset/deletion_requests.csv`; the final prediction is root-level `output.csv`.
- Required output columns, in exact order: `case_id,deletion_status,steps_json`.
- Produce one row per input request; the official dataset has 518 cases. Sort rows by `case_id` as strings.
- `deletion_status` must be `COMPLETE`, `INCOMPLETE`, or `NOT_APPLICABLE`.
- `steps_json` must be a JSON array with objects containing exactly the required seven keys: `step_no`, `phase`, `system_id`, `resource_id`, `operation`, `state`, `evidence_id`.
- Step numbers start at 1 and increase consecutively.
- For `NOT_APPLICABLE`, use `[]`.
- For `COMPLETE`, include only current-state verification steps backed by evidence.
- For `INCOMPLETE`, include relevant findings, the full policy-compliant remediation plan, and future checks. Finding evidence references must be real. Proposed remediation and future verification must have `evidence_id: ""`.
- Order phases FINDING, REMEDIATION, VERIFICATION. Within a phase, order by the allowed operation order in `problem_statement.md`, then ascending `system_id`, then ascending `resource_id`.
- Treat workflow status and operation results as claims, not proof. Reconstruct the state at `audit_at`.
- Evidence created or observed after `audit_at` must not change that case's answer.
- Do not equate missing evidence with proof of absence.
- Preserve policy-required retained records. Handle account tombstones according to the supplied conditions.
- Do not claim to execute deletion or disable data flows. The output is an audit decision and proposed plan, not an actual destructive operation.
- Never invent evidence IDs, model usage, token counts, evaluation scores, or successful test results.
- Do not place secrets, API keys, credentials, or sensitive configuration in source code, prompts, or `log.txt`.

## Architecture rules

- Parse the corpus once and build a local index shared by all cases.
- Preserve provenance for every extracted observation: evidence/file ID, source path, source type, capture/observation timestamp, system, resource, subject references, data category, observed state, and fields exposing PII.
- Use standard-library parsers for CSV, JSON, timestamps, hashes, and SQL/SQLite whenever possible.
- Inspect every supplied media type. Use text extraction first; use OCR for scanned/visual material. A failed/empty extraction must be recorded and reviewed rather than silently treated as empty evidence.
- Use exact normalized identifiers first. Link historical aliases through `user_identities.csv` and `user_audit_log.csv`. Do not use fuzzy name or similar-email matching as sole proof of identity.
- Represent ambiguity and contradictions internally. Do not convert unknown to absent.
- Keep state reconstruction, policy decisions, step generation, serialization, and UI in separate modules.
- Keep any LLM call optional, bounded, schema-constrained, and outside the authoritative policy/serialization path. A model may extract or interpret evidence; deterministic code validates its output and decides the final contract.

## Data safety and tool costs

- Default runtime/API spend is $0.
- Prefer Python standard library, `sqlite3`, `unittest`, and simple indexes. Use a free OCR engine (such as Tesseract) for images only when text extraction is necessary. Use Streamlit only for optional UI.
- No vector database, cloud infrastructure, model API, or graph database is required for the baseline.
- If using a hosted model, confirm current access limits and data-use terms first. Do not send the whole corpus or unnecessary personal data to external services.

## Definition of done

- Running `python code/main.py` reads the supplied `dataset/` files and writes root `output.csv`.
- Output passes a programmatic schema, row-count, status, step-order, and evidence-reference validator.
- All public sample cases are evaluated against `dataset/sample_output.csv` without branching on sample case IDs in the prediction pipeline.
- At least three original synthetic/adversarial tests exist outside the prediction path.
- `code/evaluation/evaluation_report.md` documents case-level, row-level, field-level, step-level, and sequence metrics; additional test cases; known failures; and improvements.
- `code/evaluation/usage_report.md` records actual model provider/name, calls, actual token counts and costs, or explicitly states zero model calls/tokens if no model was used.
- ZIP packaging excludes `dataset/`, virtual environments, caches, build artifacts, and nested archives.
- UI, if built, reads engine outputs and never makes a separate inconsistent decision.
