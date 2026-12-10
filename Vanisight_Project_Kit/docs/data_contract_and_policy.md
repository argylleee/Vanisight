# Data Contract, Policy, and Output Rules

This document summarizes the participant-facing challenge contract. If the official repository's `problem_statement.md` differs, follow the official problem statement.

## 1. Input contract

`dataset/deletion_requests.csv` fields:

```text
case_id,email,requested_at,reported_status,reported_at,audit_at,request_text
```

`reported_status` values (`COMPLETE`, `PARTIALLY_COMPLETE`, `NOT_STARTED`) are claims from the existing workflow, not proof of actual deletion. Decide from evidence available at `audit_at`.

Relevant support data:
- `user_identities.csv`: current identity snapshot.
- `user_audit_log.csv`: historical identity changes.
- `system_activity.csv`: deletion, synchronization, export, backup, restore, indexing, and related activity.
- `deletion_rules.csv`: required treatment per category and condition.
- `evidence_files.csv`: `file_id`, path, origin, and capture timestamp.
- `dataset/evidence/`: local evidence across multiple formats.
- `sample_output.csv`: public format and regression reference only.

## 2. Exact output contract

The root-level `output.csv` must contain these columns in this order:

```text
case_id,deletion_status,steps_json
```

One row per request, sorted by `case_id` as a string. The official dataset currently contains 518 requests. The script should still derive the expected count from the input and validate against the official requirement.

Allowed status values:
- `COMPLETE`
- `INCOMPLETE`
- `NOT_APPLICABLE`

Every `steps_json` must be a valid JSON array. Each step has exactly these keys:

```json
{
  "step_no": 1,
  "phase": "FINDING",
  "system_id": "account_service",
  "resource_id": "account_005",
  "operation": "REPORT_REMAINING_RECORD",
  "state": "PRESENT",
  "evidence_id": "evidence_01"
}
```

Step numbers are consecutive from 1. Field order in JSON objects is not significant; array order is.

## 3. Status rules

### NOT_APPLICABLE
No deletion request was made. Use `steps_json: []`. Do not generate deletion or verification steps for an unauthorized request.

### COMPLETE
Every relevant copy has received its policy-required treatment; active sync/import/restore paths cannot recreate the data; retained records only contain identifiers allowed by policy; required retained records remain available. Include only verification steps proving the current state. Verification steps must cite real evidence IDs.

### INCOMPLETE
At least one relevant record, identifier exposure, active data flow, or restore risk remains, or a required retention/control condition is not satisfied. Include supported findings, the complete remediation plan, and the checks required afterward. Finding steps cite real evidence IDs. Proposed remediation and future verification steps use `evidence_id: ""`.

## 4. Allowed operations and states

### FINDING operations, in this order

| Operation | State | Use |
|---|---|---|
| `REPORT_REMAINING_RECORD` | `PRESENT` | Record that should be deleted still exists. |
| `REPORT_EXPOSED_PII` | `PRESENT` | Record remains with identifiers that should be redacted/anonymized. |
| `REPORT_ACTIVE_DATA_FLOW` | `ACTIVE` | An active process can copy/recreate data. |
| `REPORT_RESTORE_RISK` | `ACTIVE` | Backup/restore path can bring data back. |

### REMEDIATION operations, in this order

| Operation | State | Use |
|---|---|---|
| `DISABLE_DATA_FLOW` | `DISABLED` | Stop the relevant data flow. |
| `BLOCK_RESTORE` | `BLOCKED` | Prevent the affected backup from restoring the subject's data. |
| `DELETE_RECORD` | `ABSENT` | Remove the entire record. |
| `REDACT_RECORD` | `REDACTED` | Keep record but remove prohibited identifying fields. |
| `ANONYMIZE_RECORD` | `ANONYMIZED` | Keep record but irreversibly unlink it from the subject. |

### VERIFICATION operations, in this order

| Operation | State | Use |
|---|---|---|
| `VERIFY_RECORD_ABSENT` | `ABSENT` | Confirm a record no longer exists. |
| `VERIFY_RECORD_PRESENT` | `PRESENT` | Confirm a policy-required retained record remains. |
| `VERIFY_RECORD_REDACTED` | `REDACTED` | Confirm prohibited identifiers were removed. |
| `VERIFY_RECORD_ANONYMIZED` | `ANONYMIZED` | Confirm record cannot be linked to the subject. |
| `VERIFY_DATA_FLOW_DISABLED` | `DISABLED` | Confirm relevant flow is inactive. |
| `VERIFY_RESTORE_BLOCKED` | `BLOCKED` | Confirm relevant data cannot be restored. |

## 5. Output step ordering

1. Phase order: `FINDING`, then `REMEDIATION`, then `VERIFICATION`.
2. Within each phase, use the operation order specified in the official problem statement (tables above).
3. Within the same operation, sort ascending by `system_id`, then ascending by `resource_id`.
4. Reassign `step_no` after sorting, starting at 1.
5. Avoid duplicate steps for the same fact/action unless the policy and evidence support distinct obligations.

## 6. Policy rules from `deletion_rules.csv`

| Data category | Condition | Required action |
|---|---|---|
| `USER_PROFILE` | Always | `DELETE` |
| `SECONDARY_IDENTIFIER` | Always | `DELETE` |
| `SEARCH_INDEX_ENTRY` | Always | `DELETE` |
| `CACHE_ENTRY` | Always | `DELETE` |
| `SUPPORT_MESSAGE` | Shared customer/agent/order context must be retained | `REDACT` |
| `SUPPORT_ATTACHMENT` | Attachment belongs only to deletion subject | `DELETE` |
| `ANALYTICS_PROFILE` | Still attributable to a user | `ANONYMIZE` |
| `PRODUCT_TELEMETRY` | Still attributable to a user | `ANONYMIZE` |
| `USER_EXPORT` | Always | `DELETE` |
| `MARKETING_PROFILE` | Always | `DELETE` |
| `EMAIL_DELIVERY_LOG` | Contains a user email address | `REDACT` |
| `SECURITY_AUDIT_LOG` | Within supplied retention period | `RETAIN` |
| `LEGAL_HOLD_RECORD` | Supplied legal hold is active | `RETAIN` |
| `BACKUP_ARCHIVE` | Restore access can be blocked | `RETAIN` plus block restore access as relevant |
| `ACCOUNT_TOMBSTONE` | Account deleted; stable `user_id` needed for retained records | `REDACT` name/email/phone/email hash; keep permitted stable reference |

Rules are conditional. If a condition is not met, do not blindly apply the example action. Preserve retention-required records. A stable internal user reference in an account tombstone may remain if that is what the policy permits; direct identifiers must not remain.

## 7. Evidence IDs

Evidence references may be a manifest `file_id`, a `system_activity.csv` `activity_id`, or a `user_audit_log.csv` `audit_id`. Validate references against those source tables. Never create evidence IDs by guessing.

The evidence manifest's capture time is not always the time of each embedded observation. Use source-specific timestamps where present and apply the `audit_at` cutoff carefully.

## 8. Request intent

Determine whether the request text actually authorizes deletion. Account-support questions, hypothetical statements, and requests unrelated to deletion are not automatically deletion requests. Requests may be multilingual. Use deterministic clear-language patterns as a first pass and an optional constrained classifier for genuine ambiguity. Do not infer intent from `reported_status` alone.
