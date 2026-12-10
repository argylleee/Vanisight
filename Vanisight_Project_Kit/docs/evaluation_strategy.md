# Evaluation Strategy

## 1. Public regression suite

Use all cases in `dataset/sample_deletion_requests.csv` and compare generated results with `dataset/sample_output.csv`. These are regression references, not a source of per-case production logic. Keep prediction code independent of the sample case IDs and expected outputs.

Compare at multiple levels. Exact row match alone does not explain why a case failed.

## 2. Required metrics

- **Case-level status accuracy:** predicted status equals expected status per case.
- **Row exact-match accuracy:** all output fields/serialized steps equal expected for each case, when exact comparison is applicable.
- **Step-level precision/recall/F1:** operations/resources/states found vs required, comparing normalized step tuples.
- **Field-level accuracy:** `phase`, `system_id`, `resource_id`, `operation`, `state`, and `evidence_id` accuracy.
- **Sequence accuracy:** full ordered steps array matches the expected order.
- **Evidence reference validity:** every cited reference exists in `evidence_files.csv`, `system_activity.csv`, or `user_audit_log.csv` as permitted.
- **Schema validity:** exact header, row count, valid statuses, valid JSON arrays, required step keys, consecutive numbers.
- **Intent-classification metrics:** precision, recall, and confusion matrix for deletion vs non-deletion requests if labeled tests exist.

Do not claim the 32 public samples are sufficient to measure full-dataset generalization. The hidden evaluation determines final performance.

## 3. Required original test cases

Create at least three independent additional cases, preferably six:

1. **Historical email:** old alias appears in a stale resource, current email is clean.
2. **Lookalike identity decoy:** similar email belongs to another person and must not be claimed as the subject.
3. **Temporal leakage:** only evidence captured/observed after `audit_at` shows the residual; ignore it for the earlier audit.
4. **Active connector:** no visible records remain but an enabled connector can recreate a copy.
5. **Retention + tombstone:** retain security/legal data when the supplied condition requires it; redact prohibited fields while preserving only the allowed stable tombstone reference.
6. **NOT_APPLICABLE:** message is not a deletion request; status must be `NOT_APPLICABLE`, with `[]`.

Make synthetic data small and deterministic. Expected results must be defined by a test author or independent expected fixture, not generated from the same function being tested. Never use these custom cases to hardcode production answers.

## 4. Failure triage order

1. Subject linked to wrong user or alias omitted.
2. Evidence after `audit_at` used or valid earlier evidence excluded.
3. Direct record or active data flow missed.
4. Policy category/condition wrong, particularly retention, shared support content, backups, or tombstones.
5. Correct finding but wrong operation/state/evidence ID.
6. Missing or extra verification step.
7. Sequence ordering or duplicate steps.
8. CSV/JSON serialization error.

Fix shared root causes, not individual case IDs.

## 5. Evaluation workflow

Suggested commands (adapt file names to actual implementation):

```bash
python code/main.py
python code/evaluation/main.py
python starter_tools/validate_output.py --dataset dataset --output output.csv
```

Run the public regression suite after each material change. Add a report entry documenting the failure, root cause, fix, and rerun metric.

## 6. Report contents

`code/evaluation/evaluation_report.md` should contain:
- environment and commands used;
- input/test set sizes;
- case-level status accuracy;
- row-level, field-level, step-level, evidence-reference, and sequence metrics where measurable;
- at least three original evaluation cases with expected behavior and outcome;
- top failures found and improvements made;
- limitations and remaining known issues.

`code/evaluation/usage_report.md` should contain actual full-dataset run information:
- provider and exact model name, or no model used;
- model-call count by model;
- input tokens, output tokens, total tokens, and mean tokens per request;
- actual or defensibly estimated total/per-case cost, with pricing date and calculation if using a provider;
- per-model and overall totals for multi-model systems.

If no model calls occur, state zero calls, zero tokens, and $0 API cost. Do not invent a token count for local OCR or ordinary Python processing.
