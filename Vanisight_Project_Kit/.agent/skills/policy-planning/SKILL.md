---
name: policy-planning
description: Use when mapping Vanisight resources to deletion_rules.csv treatment, generating FINDING/REMEDIATION/VERIFICATION steps, deciding COMPLETE/INCOMPLETE/NOT_APPLICABLE, or serializing output.csv.
---

# Skill: Policy Compilation and Output Planning

## Use when
Mapping resources to required treatment, generating finding/remediation/verification steps, or serializing output.

## Steps
1. Load `deletion_rules.csv` at runtime; do not copy case-specific outputs into code.
2. Resolve each identified record's category and evaluate the category's condition.
3. Preserve records that the rule requires to retain. For tombstones, keep only policy-permitted identifiers.
4. Emit findings only for supported current violations or active risks, with valid source evidence.
5. Map each finding to the operation/state defined by the official problem statement.
6. Generate the remediation plan with blank `evidence_id`; these are proposed operations, not observed execution.
7. Generate future verification obligations with blank `evidence_id` for incomplete requests.
8. For complete requests, emit only current-state verifications with real evidence IDs.
9. For `NOT_APPLICABLE`, emit no steps.
10. Sort phase → operation order from the official statement → `system_id` → `resource_id`; assign consecutive `step_no` only after sorting.
11. Serialize `steps_json` with `json.dumps` and CSV with `csv.writer`/`csv.DictWriter`.

## Do not
- let an LLM invent operations or evidence IDs;
- use operations not listed in the official statement;
- mark data complete solely because the workflow reports complete;
- delete a retained record because its identifiers appear in a deletion request;
- include findings or remediation in COMPLETE outputs;
- use non-empty evidence IDs for proposed remediation/future checks in INCOMPLETE outputs.

## Done when
Every emitted step maps to a real finding, policy obligation, or required verification; all enum pairs and ordering validate.
