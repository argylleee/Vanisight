# Vanisight Architecture

## 1. Product objective

**Temporal Evidence Fusion for Verified Data Deletion**: establish what was true for a subject at the request's `audit_at`, across systems and historical identifiers, then generate a deterministic and auditable decision and plan.

The product is not a tool that actually executes destructive deletions. It audits evidence and proposes remediation/verification steps.

## 2. Design principles

1. **Evidence before claims:** operation logs and workflow statuses are not proof of the current state.
2. **Time-scoped truth:** no fact after `audit_at` may affect the decision for that case.
3. **Identity before search:** discover current and historical aliases first.
4. **Policy is executable:** derive operations from `deletion_rules.csv`, not generated prose.
5. **Provenance travels with every fact:** retain the source evidence ID and observed timestamp.
6. **Unknown is not absent:** lack of a matching result is a gap unless the search scope and result prove absence.
7. **Deterministic output:** sorting, operation mapping, JSON serialization, and validation are implemented in code.
8. **AI is an optional interpreter:** use it for language or visual ambiguity, not as an unconstrained final-answer writer.
9. **One-time corpus processing:** index the evidence once and reuse it across all requests.

## 3. Components

### A. Input and policy loader

Read and validate:
- `deletion_requests.csv`
- `user_identities.csv`
- `user_audit_log.csv`
- `system_activity.csv`
- `deletion_rules.csv`
- `evidence_files.csv`
- `sample_deletion_requests.csv` and `sample_output.csv` for evaluation only

Do not use sample outputs to route or hardcode individual production cases.

### B. Evidence ingestion

Parse all evidence paths in `evidence_files.csv`:
- CSV: `csv` module or pandas if needed.
- JSON: standard `json` parser; recursively walk nested records.
- SQL: inspect SQL text; execute SQLite-compatible snapshots in isolated in-memory databases. Treat databases as untrusted input and avoid arbitrary side effects. Do not execute files through a privileged production connection.
- LOG/TXT: parse timestamps and key/value structures, while preserving raw excerpts and provenance.
- PDF: text extraction (pypdf or PyMuPDF); fallback to OCR where the PDF is image-only.
- PNG: OCR using Tesseract; preprocess with Pillow if needed. Use a VLM only if visual layout/state cannot be inferred safely from OCR.

For each file, track `parsed`, `partially_parsed`, `failed`, or `not_applicable` plus an error message. Do not silently skip a file.

### C. Canonical observation store

Recommended internal observation shape (adapt fields to the evidence actually available):

```json
{
  "evidence_id": "evidence_92",
  "source_path": "evidence/records/service_resource_export_20260915_114455.json",
  "source_type": "json",
  "captured_at": "2026-09-15T11:44:55Z",
  "observed_at": "2026-09-15T10:36:41Z",
  "system_id": "analytics_platform",
  "resource_id": "analytics_3697",
  "data_category": "ANALYTICS_PROFILE",
  "subject_refs": ["user_123", "person@example.com"],
  "observed_state": "PRESENT",
  "exposed_fields": ["email"],
  "details": {}
}
```

This is an internal illustrative schema. Do not fabricate example values in real output. Store raw evidence or a safe pointer to the relevant excerpt. Use an index keyed by normalized email, phone, email hash, stable user ID, resource ID, and system/resource pair.

### D. Identity resolver

Start from the request email. Resolve its subject with the current identity table and audit history. Build the current-and-historical alias set for that stable user ID.

- Normalize email casing/whitespace and Unicode consistently.
- Normalize phone numbers conservatively; retain original values for evidence.
- Use only known hashing conventions for email hashes.
- Follow `user_audit_log.csv` changes as a timeline, not merely an unordered list of values.
- Do not merge people on names alone or based only on lookalike emails.
- If an identity link remains ambiguous, record that ambiguity for review and avoid claiming unsupported records belong to the subject.

### E. Temporal evidence fusion

For each case:
1. Parse `audit_at` as timezone-aware UTC.
2. Select only observations whose capture and relevant observation times are not later than the cutoff, consistent with the source semantics.
3. Group observations by `(system_id, resource_id)` and resolve contradictory observations in context.
4. Separate resource state from operation claims and from process/configuration state.
5. Compare primary database, regional/read/reporting/failover replicas, search, analytics, support, exports, caches, logs, archives, and identity tombstones as applicable.
6. Track active sync/import/replication/restore paths separately from residual records.
7. Preserve conflicting observations and source references internally. Prefer authoritative direct readbacks/snapshots only when their time and scope support the conclusion.

Do not simply take the latest timestamp globally: the latest evidence in one system does not establish the current state of all systems.

### F. Policy compiler and resurrection detector

For each relevant resource, determine its data category and evaluate the condition in `deletion_rules.csv`. Generate the required operation. Retention policies are exceptions to deleting data, not failures by themselves when their conditions hold.

A deletion is incomplete if relevant records require treatment and have not received it, prohibited identifiers remain, a relevant data flow remains active, or a restorable backup can recreate personal data. A backup may be retained if the policy says so, but restore access must be blocked when the rule applies.

### G. Step planner

Create step objects from typed findings, policy actions, and verification obligations. Do not have an LLM author final serialized steps.

- `NOT_APPLICABLE`: `[]`.
- `COMPLETE`: only verification steps that prove the current state, with evidence IDs.
- `INCOMPLETE`: evidence-backed findings; complete proposed remediation; proposed future verification.

Finding/complete-verification evidence must point to a real `file_id`, `activity_id`, or `audit_id`. Proposed remediation and future verification use an empty evidence ID.

### H. Serializer and validator

Serialize `steps_json` as compact JSON with a proper CSV writer. Validate all invariants before writing the final root-level `output.csv`. Fail loudly on invalid schema rather than producing a superficially complete file.

### I. Optional Streamlit UI

Build a local, read-only interface that displays engine decisions, evidence, timelines, flows, and remediation. It must consume the same persisted engine result and not implement its own decision logic.

## 4. Suggested repository modules

```text
code/
├── main.py
├── ingestion/       # CSV, JSON, SQL, text/log, PDF, image parsing
├── identity/        # alias construction and matching
├── evidence/        # observation store, indexes, temporal engine
├── policy/          # rules loader, state evaluator, action planner
├── output/          # serializer and validator
├── ui/              # optional Streamlit pages
└── evaluation/      # public sample tests, adversarial tests, reports
```

Start with a small implementation. A graph database is not required; dictionaries, adjacency lists, and SQLite are enough for 518 cases. Add a dependency only when a measurable need justifies it.

## 5. Core data flow

```text
Input CSVs + manifest + local evidence
        ↓
Parsers and extraction diagnostics
        ↓
Canonical observations + provenance indexes
        ↓
Per-case request intent and subject identity
        ↓
Time-filtered resource and data-flow reconstruction
        ↓
Policy evaluation and resurrection checks
        ↓
Deterministic ordered plan
        ↓
CSV/JSON validation → output.csv
        ↓
Sample regression + adversarial evaluation + reports
```

## 6. Engineering trade-offs

- **Use SQLite rather than a graph database** for first version; lower setup and enough performance.
- **Use exact indexes before semantic retrieval**. Embeddings are not a substitute for searching identifiers and structured resource IDs.
- **Parse once, answer many**. Do not reread all files for every case.
- **No LLM mandatory path**. Local parsers and code remain the fallback and source of truth.
- **No frontend until the CSV passes tests**. The UI is a demo layer, not the scoring engine.
