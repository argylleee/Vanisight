# Vanisight UI Proposal

**Product name:** Vanisight  
**Product descriptor:** Temporal Data Erasure Assurance  
**Tagline:** See what deletion leaves behind.

## 1. UI purpose

The UI is a presentation and investigation layer over the deterministic audit engine. It should explain why a request is `COMPLETE`, `INCOMPLETE`, or `NOT_APPLICABLE`, show the evidence supporting that result, visualize potential data recreation paths, and expose the ordered remediation/verification plan.

The UI is optional for the challenge's core scoring. Build it only after the batch prediction output is reproducible and evaluated.

## 2. Recommended stack

- Streamlit for local Python UI.
- Existing engine output and normalized observation/index stores as data sources.
- Streamlit-native tables, metrics, filters, and charts first.
- Optional Graphviz/dot graph for data-lineage visualizations only if it installs and runs reliably.
- Avoid a separate JavaScript frontend, hosted database, login system, or deployment during the 10-hour core build.

## 3. Navigation

Keep three top-level views:
1. **Overview**
2. **Investigations**
3. **Evidence & Remediation** (case context selected from Investigations)

Use a restrained, enterprise visual style: white/light neutral canvas, slate/charcoal typography, one muted indigo or blue accent, thin borders, deliberate whitespace, minimal icons, and no decorative gradients or generic AI-chat visuals. Use a clear sans-serif font. The interface should feel like a data-governance/security tool, not a chatbot wrapper.

## 4. View A — Overview

### Header
- Wordmark: `Vanisight`
- Descriptor: `Temporal Data Erasure Assurance`
- Small supporting line: `See what deletion leaves behind.`
- Data/source timestamp and current run identifier if available.

### KPI cards
- Requests audited
- COMPLETE
- INCOMPLETE
- NOT_APPLICABLE
- Cases with active recreation risk (only if the engine emits a grounded metric)

Do not create a metric whose underlying computation is not implemented. Avoid exposing raw emails or phones on the overview screen.

### Main sections
- Status distribution chart.
- Recent/high-risk case table with case ID, status, residual resource count, active flow/restore risk count, and audit cutoff.
- Filters for status, system, data category, and risk type when those fields are present in engine results.
- Link/select a case to open its investigation.

## 5. View B — Investigations

### Case selector and summary
- Search/filter by `case_id` and status.
- Show submitted email in a detail view only; mask it where practical.
- Display `requested_at`, `reported_at`, `audit_at`, and `reported_status` separately so workflow claims are not confused with verified state.
- Show the engine's deletion-intent classification and the supporting request excerpt if available.

### Identity chain
- Stable user ID.
- Current identifiers.
- Historical email/phone/hash aliases supported by audit records.
- Explicit source/reference for each alias and the time range when it applied.
- Warnings for ambiguous identity resolution or conflicting evidence.

### Temporal timeline
- Timeline by resource and system with event/observation timestamps.
- Mark the `audit_at` cutoff with a visible vertical line or label.
- Visually distinguish observed record state, claimed operation results, and configuration/process state.
- Hide or clearly gray out post-cutoff evidence; never let it drive the selected case's decision.

### Resource table
Columns: system, resource ID, category, observed state, identifiers exposed, observation time, evidence ID, policy treatment, and confidence/uncertainty if that field is actually defined.

## 6. View C — Evidence & Remediation

### Evidence inspector
- Evidence ID and source path.
- Capture timestamp and embedded observation timestamp when both exist.
- System/resource reference and a short sanitized excerpt.
- Extraction status: parsed, partial, failed.
- Source format badge: CSV/JSON/SQL/LOG/PDF/PNG.

### Data lineage / resurrection risk
- Nodes for systems/resources and edges for observed sync, import, replication, or restore paths.
- Highlight active paths the engine has evidence for.
- Explain why a path is considered active, with source reference and timestamp.
- Do not infer an edge merely because two records look similar.
- If a graph cannot be grounded, show a table of source → destination/resource relationships instead of drawing speculative links.

### Ordered plan
- Group steps into FINDING, REMEDIATION, VERIFICATION.
- Show `step_no`, operation, system, resource, state, evidence reference, and whether the step is observed/current or proposed/future.
- For COMPLETE, show only supported verification steps.
- For INCOMPLETE, label remediation and subsequent verification as proposed, not executed.
- For NOT_APPLICABLE, clearly show that no deletion workflow is authorized and no steps are present.

### Export
- Download the exact validated `output.csv`.
- Optionally download a human-readable per-case audit summary, but do not replace or alter the required CSV.

## 7. UI behavior and states

- Loading: show which case/run is being loaded; don't claim processing completion prematurely.
- Empty results: say no matching evidence was found in the searched scope, not that data definitely does not exist, unless the engine can prove completeness of scope.
- Conflicting evidence: show both source references and explain the conflict.
- Extraction failure: expose file ID and parser error. Do not silently represent the file as an empty record set.
- Proposed action: visually distinguish from completed action.
- Evidence details: escape source text; never render arbitrary HTML embedded in evidence.

## 8. Read-only and local-first security

- Default to local execution on localhost.
- Do not connect the UI to production systems or execute destructive actions.
- Avoid raw PII in overview tables and application logs.
- Never send evidence to a hosted model from the UI without an explicit, informed configuration step.
- Do not claim authentication or enterprise security controls unless actually implemented.

## 9. Suggested implementation order

1. A single Streamlit app that loads run artifacts.
2. Overview cards and case table.
3. Investigation case detail and evidence table.
4. Ordered remediation rendering and CSV download.
5. Timeline visualization.
6. Lineage graph only if time remains and edges are evidence-grounded.

## 10. UI success criteria

- UI reads the engine's results; no duplicated business logic.
- User can open any case and trace key conclusions to evidence.
- Audit cutoff and post-cutoff evidence are visually clear.
- Proposed actions are not represented as executed actions.
- CSV download is byte-for-byte equivalent to the validated root output (or a re-serialized file that passes the same validator).
- The UI remains optional and does not break `python code/main.py` or the grading flow.
