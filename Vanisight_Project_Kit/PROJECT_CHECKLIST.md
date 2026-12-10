# Vanisight Build and Submission Checklist

## Before implementation
- [ ] Clone the official repository and read its official AGENTS.md and problem statement.
- [ ] Keep official `AGENTS.md` and `log.txt` rules intact.
- [ ] Inspect all headers and counts; understand policy conditions and required step ordering.
- [ ] Run the evidence inventory helper.

## Core engine
- [ ] Every manifest file has an extraction result (parsed/partial/failed).
- [ ] Current identity and chronological historical aliases resolved.
- [ ] Search works across IDs, emails, phones, hashes, and confirmed resource references.
- [ ] Timestamps are timezone-aware; observations after `audit_at` excluded.
- [ ] Primary/replica state and process configuration are evaluated independently.
- [ ] Sync/import/replication/restore risks are checked.
- [ ] Policy conditions evaluated from `deletion_rules.csv` at runtime.
- [ ] Retention and account tombstone rules handled correctly.
- [ ] Step objects generated deterministically and sorted correctly.
- [ ] Root-level `output.csv` written with exact schema.

## Evaluation
- [ ] Public sample regression run completed.
- [ ] At least three independent adversarial tests created; preferably six listed in the evaluation spec.
- [ ] Wrong-identity, temporal-leakage, missing-resource, active-flow, retention, and format errors investigated.
- [ ] Status, field, step, reference, and sequence metrics measured.
- [ ] `code/evaluation/evaluation_report.md` has actual results, cases, failures, and improvements.
- [ ] `code/evaluation/usage_report.md` has actual call/token/cost numbers or zero if no model was used.

## Optional UI
- [ ] Core batch output passes tests before UI work starts.
- [ ] Overview, Investigations, Evidence & Remediation views read real engine artifacts.
- [ ] UI distinguishes evidence from claims and proposed actions from executed actions.
- [ ] Audit cutoff is clear; no post-cutoff leakage.
- [ ] Raw PII is minimized in overview and logs.
- [ ] CSV download validates against the same output contract.

## Submission
- [ ] Final run produces 518 rows and exact header.
- [ ] Starter validator passes; semantic evaluator run reviewed.
- [ ] `code.zip` contains code, README, both evaluation reports, and required prompts/config.
- [ ] `code.zip` excludes `dataset/`, virtualenvs, node_modules, caches, build files, and nested archives.
- [ ] ZIP contains no secrets or `.env` files.
- [ ] Official `log.txt` exists, follows the official format, and contains no secrets.
- [ ] Challenge submission page and deadline verified from official HackerRank/repository sources.
