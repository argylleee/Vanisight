# AI Judge Interview Preparation

## 30-second product explanation

Vanisight is a temporal evidence-fusion engine for verifying data deletion across distributed systems. It resolves current and historical identifiers, reconstructs what was true at the audit cutoff from local evidence, detects residual records and active recreation paths, applies the supplied deletion policy, and produces a validated, ordered remediation and verification plan. The final decision path is deterministic and evidence-backed rather than an unconstrained LLM response.

## Architecture explanation

1. **Ingestion:** parse the provided CSV, JSON, SQL, logs, text, PDFs, and screenshots into normalized observations with source IDs and timestamps.
2. **Identity:** resolve the request email to a stable user ID and all supported historical aliases.
3. **Temporal fusion:** filter by `audit_at`, compare systems/replicas, and distinguish direct record state from workflow claims.
4. **Resurrection analysis:** identify active sync/import/replication/restore routes that could re-create data.
5. **Policy compiler:** map every relevant resource to the condition-specific action defined by `deletion_rules.csv`.
6. **Planner/validator:** deterministically order findings, remediation, and verification and enforce the exact CSV/JSON contract.
7. **Evaluation:** compare public samples and independent synthetic tests, including temporal leakage, identity decoys, live flows, retention, and non-deletion intent.

## Why not let an LLM decide everything?

The evaluator requires exact statuses, valid evidence IDs, exact operation/state pairs, and deterministic sequence order. Structured parsers and rules are easier to test and reproduce. AI is optional for ambiguous language or visual extraction; every model output is validated against evidence before use.

## Why no graph database?

The corpus size and case count do not justify graph infrastructure. Indexed dictionaries and SQLite can represent the alias/resource/data-flow graph with less setup. This keeps the project runnable and free.

## What the system does not claim

- It does not perform destructive deletion.
- It does not know that data is absent merely because no match was found.
- It does not use evidence later than `audit_at` for that case.
- It does not claim an accuracy level without reporting a measured evaluation.
- It does not treat a proposed remediation step as an executed operation.

## Honest limitations to discuss

- Evidence may contradict itself or fail to identify all subject links.
- OCR and nested evidence extraction can miss details; extraction status and errors must be visible.
- Public sample metrics are small and may not predict the hidden test distribution.
- A data flow can only be labeled active when the supplied evidence supports that state at the audit cutoff.
- Hosted model free tiers and terms may change, so the core implementation should not depend on them.

## Demonstration path

1. Show overview with actual generated counts.
2. Open a case with a residual record or exposed identifier.
3. Explain the identity link and supporting evidence reference.
4. Show the audit cutoff and why future evidence was excluded.
5. Show any active data flow or restore risk.
6. Walk through the ordered remediation and future verification steps.
7. Show validator/evaluation results and download the root-level output CSV.

Do not choose a case based on hardcoded demo-only behavior. Use a real case from the generated output and explain its actual evidence.
