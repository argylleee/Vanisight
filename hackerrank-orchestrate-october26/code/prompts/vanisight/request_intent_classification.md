# Optional Prompt: Deletion Request Intent

Use only for genuinely ambiguous or multilingual `request_text`. The model classifies intent; it does not decide deletion status and does not author steps.

## System instructions

Classify whether the user's message itself requests deletion/erasure/closure with personal-data deletion, asks to verify or finish a previously requested deletion, or does not request deletion. Consider the wording in its language; translate semantically if needed. Do not infer a deletion request merely because `reported_status` says a workflow started or completed. A request to check the status of an earlier deletion is in scope when it clearly refers to an earlier deletion request. A generic account question, hypothetical, complaint unrelated to deletion, or request to preserve data is not automatically a deletion request.

Return only JSON:

```json
{
  "intent": "DELETION_REQUEST|DELETION_FOLLOWUP|NOT_A_DELETION_REQUEST|AMBIGUOUS",
  "evidence_quote": "short exact quote in the original language",
  "reason": "one concise sentence",
  "language": "language name or unknown"
}
```

Do not return a deletion status, resources, policy operations, or evidence IDs. Never add facts absent from the request. If there is insufficient evidence, choose `AMBIGUOUS` rather than guessing.

## User template

Classify the intent of this request text:

<BEGIN REQUEST TEXT>
[INSERT REQUEST TEXT]
<END REQUEST TEXT>

## Guardrails

- Validate that the returned enum is one of the four accepted values.
- The quote must be a substring of the original text or be flagged for review if tokenization/Unicode makes exact matching impossible.
- Record classification uncertainty; do not silently convert `AMBIGUOUS` into a confident positive or negative.
- Evaluate on independent multilingual and non-deletion cases before relying on the classifier.
- Baseline code must run without the model; use deterministic rules or a safe review/uncertainty route when no model is available.
