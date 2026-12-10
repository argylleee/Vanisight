---
name: evaluation-validation
description: Use when creating Vanisight regression tests, computing metrics, validating output.csv, writing evaluation/usage reports, or producing code.zip for submission.
---

# Skill: Evaluation, Validator, and Submission Packaging

## Use when
Creating regression tests, calculating metrics, validating `output.csv`, writing the required reports, or producing `code.zip`.

## Steps
1. Run the official entry point to produce root `output.csv`.
2. Parse its header and rows using Python's CSV parser, not naive comma splitting.
3. Compare case count and IDs against the input; check exact row count and sorting.
4. Parse each `steps_json`; assert arrays, exact seven-key step objects, consecutive step numbers, valid phase/operation/state mapping, evidence IDs, and phase/operation/system/resource ordering.
5. Assert status-specific rules: NOT_APPLICABLE → `[]`; COMPLETE → only evidence-backed verification; INCOMPLETE → supported findings plus proposed actions and future checks.
6. Run the public 32-case sample regression; do not branch prediction code by sample IDs.
7. Add at least three independent synthetic tests; recommended edge cases are listed in `docs/evaluation_strategy.md`.
8. Calculate case, row, field, step, reference, sequence, and schema metrics from actual comparisons.
9. Complete reports with real outcomes and exact model/token/cost usage. Do not fabricate values.
10. Package code only; exclude data/corpus, environment, caches, builds, and nested archives. Check archive contents and secrets.

## Done when
The output validator and regression suite run reproducibly; required report files are present; the ZIP is clean; the official transcript is included as a separate submission item, not invented.
