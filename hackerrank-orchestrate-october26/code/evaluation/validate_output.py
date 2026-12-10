#!/usr/bin/env python3
"""Contract validator for Vanisight output.csv. Uses only Python's standard library.

Run from the challenge repository root:
  python code/evaluation/validate_output.py --dataset dataset --output output.csv

This validates format, enum mappings, sorting, evidence references, and that no cited evidence postdates audit_at. It does not
prove the semantic correctness of inferred findings or the truth of an evidence claim.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path
from typing import Any

HEADER = ["case_id", "deletion_status", "steps_json"]
STATUSES = {"COMPLETE", "INCOMPLETE", "NOT_APPLICABLE"}
STEP_KEYS = {"step_no", "phase", "system_id", "resource_id", "operation", "state", "evidence_id"}
PHASE_ORDER = {"FINDING": 0, "REMEDIATION": 1, "VERIFICATION": 2}
OPERATION_ORDER = {
    "REPORT_REMAINING_RECORD": 0,
    "REPORT_EXPOSED_PII": 1,
    "REPORT_ACTIVE_DATA_FLOW": 2,
    "REPORT_RESTORE_RISK": 3,
    "DISABLE_DATA_FLOW": 0,
    "BLOCK_RESTORE": 1,
    "DELETE_RECORD": 2,
    "REDACT_RECORD": 3,
    "ANONYMIZE_RECORD": 4,
    "VERIFY_RECORD_ABSENT": 0,
    "VERIFY_RECORD_PRESENT": 1,
    "VERIFY_RECORD_REDACTED": 2,
    "VERIFY_RECORD_ANONYMIZED": 3,
    "VERIFY_DATA_FLOW_DISABLED": 4,
    "VERIFY_RESTORE_BLOCKED": 5,
}
OP_PHASE = {
    "REPORT_REMAINING_RECORD": "FINDING",
    "REPORT_EXPOSED_PII": "FINDING",
    "REPORT_ACTIVE_DATA_FLOW": "FINDING",
    "REPORT_RESTORE_RISK": "FINDING",
    "DISABLE_DATA_FLOW": "REMEDIATION",
    "BLOCK_RESTORE": "REMEDIATION",
    "DELETE_RECORD": "REMEDIATION",
    "REDACT_RECORD": "REMEDIATION",
    "ANONYMIZE_RECORD": "REMEDIATION",
    "VERIFY_RECORD_ABSENT": "VERIFICATION",
    "VERIFY_RECORD_PRESENT": "VERIFICATION",
    "VERIFY_RECORD_REDACTED": "VERIFICATION",
    "VERIFY_RECORD_ANONYMIZED": "VERIFICATION",
    "VERIFY_DATA_FLOW_DISABLED": "VERIFICATION",
    "VERIFY_RESTORE_BLOCKED": "VERIFICATION",
}
OP_STATE = {
    "REPORT_REMAINING_RECORD": "PRESENT",
    "REPORT_EXPOSED_PII": "PRESENT",
    "REPORT_ACTIVE_DATA_FLOW": "ACTIVE",
    "REPORT_RESTORE_RISK": "ACTIVE",
    "DISABLE_DATA_FLOW": "DISABLED",
    "BLOCK_RESTORE": "BLOCKED",
    "DELETE_RECORD": "ABSENT",
    "REDACT_RECORD": "REDACTED",
    "ANONYMIZE_RECORD": "ANONYMIZED",
    "VERIFY_RECORD_ABSENT": "ABSENT",
    "VERIFY_RECORD_PRESENT": "PRESENT",
    "VERIFY_RECORD_REDACTED": "REDACTED",
    "VERIFY_RECORD_ANONYMIZED": "ANONYMIZED",
    "VERIFY_DATA_FLOW_DISABLED": "DISABLED",
    "VERIFY_RESTORE_BLOCKED": "BLOCKED",
}


def read_csv(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames is None:
            raise ValueError(f"No header in {path}")
        return list(reader.fieldnames), list(reader)


def evidence_ids(dataset: Path) -> dict[str, str]:
    """Every citable ID mapped to the time it was captured or happened."""
    ids: dict[str, str] = {}
    for name, id_col, time_col in (("evidence_files.csv", "file_id", "captured_at"),
                                   ("system_activity.csv", "activity_id", "event_time"),
                                   ("user_audit_log.csv", "audit_id", "event_time")):
        path = dataset / name
        if path.exists():
            _, rows = read_csv(path)
            ids.update((r[id_col], r.get(time_col, "")) for r in rows if r.get(id_col))
    return ids


def sort_key(step: dict[str, Any]) -> tuple[Any, ...]:
    op = step.get("operation", "")
    return (
        PHASE_ORDER.get(step.get("phase", ""), 999),
        OPERATION_ORDER.get(op, 999),
        str(step.get("system_id", "")),
        str(step.get("resource_id", "")),
    )


def validate(dataset: Path, output: Path) -> list[str]:
    errors: list[str] = []
    requests_path = dataset / "deletion_requests.csv"
    if not requests_path.exists():
        return [f"Input requests file not found: {requests_path}"]
    _, requests = read_csv(requests_path)
    expected_ids = [r.get("case_id", "") for r in requests]
    expected_set = set(expected_ids)
    cutoffs = {r.get("case_id", ""): r.get("audit_at", "") for r in requests}
    allowed_evidence = evidence_ids(dataset)

    if not output.exists():
        return [f"Output file not found: {output}"]
    header, rows = read_csv(output)
    if header != HEADER:
        errors.append(f"Header mismatch: expected {HEADER!r}; got {header!r}")
    if len(rows) != len(requests):
        errors.append(f"Row count mismatch: expected {len(requests)}; got {len(rows)}")

    actual_ids = [r.get("case_id", "") for r in rows]
    if len(actual_ids) != len(set(actual_ids)):
        errors.append("Duplicate case_id values detected")
    if set(actual_ids) != expected_set:
        missing = sorted(expected_set - set(actual_ids))[:10]
        extra = sorted(set(actual_ids) - expected_set)[:10]
        errors.append(f"Input/output case IDs differ; missing sample={missing}; extra sample={extra}")
    if actual_ids != sorted(actual_ids):
        errors.append("Rows are not sorted by case_id as strings")

    for row_idx, row in enumerate(rows, start=2):
        case_id = row.get("case_id", "")
        status = row.get("deletion_status", "")
        if status not in STATUSES:
            errors.append(f"CSV row {row_idx} ({case_id}): invalid deletion_status {status!r}")
        try:
            steps = json.loads(row.get("steps_json", ""))
        except (json.JSONDecodeError, TypeError) as exc:
            errors.append(f"CSV row {row_idx} ({case_id}): steps_json is invalid JSON: {exc}")
            continue
        if not isinstance(steps, list):
            errors.append(f"CSV row {row_idx} ({case_id}): steps_json must be a JSON array")
            continue
        if status == "NOT_APPLICABLE" and steps != []:
            errors.append(f"CSV row {row_idx} ({case_id}): NOT_APPLICABLE must have []")
        if status == "COMPLETE" and any(not isinstance(s, dict) or s.get("phase") != "VERIFICATION" for s in steps):
            errors.append(f"CSV row {row_idx} ({case_id}): COMPLETE may contain only VERIFICATION steps")

        normalized_for_order: list[dict[str, Any]] = []
        for pos, step in enumerate(steps, start=1):
            if not isinstance(step, dict):
                errors.append(f"CSV row {row_idx} ({case_id}): step {pos} is not an object")
                continue
            if set(step.keys()) != STEP_KEYS:
                errors.append(f"CSV row {row_idx} ({case_id}): step {pos} keys differ; expected {sorted(STEP_KEYS)}, got {sorted(step.keys())}")
            if step.get("step_no") != pos:
                errors.append(f"CSV row {row_idx} ({case_id}): step_no at array index {pos} must be {pos}")
            phase, op, state = step.get("phase"), step.get("operation"), step.get("state")
            if phase not in PHASE_ORDER:
                errors.append(f"CSV row {row_idx} ({case_id}): step {pos} invalid phase {phase!r}")
            if op not in OP_PHASE:
                errors.append(f"CSV row {row_idx} ({case_id}): step {pos} invalid operation {op!r}")
            else:
                if phase != OP_PHASE[op]:
                    errors.append(f"CSV row {row_idx} ({case_id}): step {pos} phase does not match operation {op}")
                if state != OP_STATE[op]:
                    errors.append(f"CSV row {row_idx} ({case_id}): step {pos} state does not match operation {op}; expected {OP_STATE[op]!r}")
            for field in ("system_id", "resource_id", "evidence_id"):
                if not isinstance(step.get(field), str):
                    errors.append(f"CSV row {row_idx} ({case_id}): step {pos} {field} must be a string")
            evidence_id = step.get("evidence_id")
            if evidence_id in allowed_evidence and allowed_evidence[evidence_id] > cutoffs.get(case_id, ""):
                errors.append(f"CSV row {row_idx} ({case_id}): step {pos} cites {evidence_id}, captured after audit_at")
            if status == "COMPLETE" and evidence_id not in allowed_evidence:
                errors.append(f"CSV row {row_idx} ({case_id}): COMPLETE step {pos} must cite a valid evidence ID")
            elif status == "INCOMPLETE":
                if phase == "FINDING" and evidence_id not in allowed_evidence:
                    errors.append(f"CSV row {row_idx} ({case_id}): FINDING step {pos} must cite a valid evidence ID")
                if phase in {"REMEDIATION", "VERIFICATION"} and evidence_id != "":
                    errors.append(f"CSV row {row_idx} ({case_id}): proposed {phase} step {pos} must have empty evidence_id")
            normalized_for_order.append(step)

        if normalized_for_order:
            if normalized_for_order != sorted(normalized_for_order, key=sort_key):
                errors.append(f"CSV row {row_idx} ({case_id}): steps are not in required phase/operation/system/resource order")
        if status == "INCOMPLETE":
            if not any(isinstance(s, dict) and s.get("phase") == "FINDING" for s in steps):
                errors.append(f"CSV row {row_idx} ({case_id}): INCOMPLETE must include at least one FINDING step")
            if not any(isinstance(s, dict) and s.get("phase") == "REMEDIATION" for s in steps):
                errors.append(f"CSV row {row_idx} ({case_id}): INCOMPLETE must include at least one REMEDIATION step")
            if not any(isinstance(s, dict) and s.get("phase") == "VERIFICATION" for s in steps):
                errors.append(f"CSV row {row_idx} ({case_id}): INCOMPLETE must include at least one VERIFICATION step")

    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=Path("dataset"))
    parser.add_argument("--output", type=Path, default=Path("output.csv"))
    args = parser.parse_args()
    try:
        errors = validate(args.dataset, args.output)
    except Exception as exc:  # report parse/setup errors without a confusing traceback by default
        print(f"VALIDATION ERROR: {exc}", file=sys.stderr)
        return 2
    if errors:
        print(f"FAILED: {len(errors)} validation issue(s)")
        for error in errors[:200]:
            print(f"- {error}")
        if len(errors) > 200:
            print(f"- ... {len(errors) - 200} more issue(s) omitted")
        return 1
    print("PASS: output header, row count, IDs, JSON steps, enum mappings, references, and ordering validated.")
    print("Note: structural validation does not prove that each inference is semantically correct.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
