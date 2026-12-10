"""deletion_rules.csv as code: the required action per data category, and what each action means as steps."""
import csv
from pathlib import Path
from typing import Dict, Optional, Tuple

FLOW = "DATA_FLOW"        # not a data category in the rules file, but an active flow can recreate deleted data
BACKUP = "BACKUP_ARCHIVE"  # retained, with restore access that must be blocked (rule condition)

# The system that owns each category's records. Steps name the owner, not the replica or collector that reported it.
CATEGORY_SYSTEM = {
    "USER_PROFILE": "account_service",
    "SEARCH_INDEX_ENTRY": "search_service",
    "SUPPORT_MESSAGE": "support_platform",
    "SUPPORT_ATTACHMENT": "support_platform",
    "ANALYTICS_PROFILE": "analytics_platform",
    "USER_EXPORT": "export_service",
    "ACCOUNT_TOMBSTONE": "identity_service",
    "SECURITY_AUDIT_LOG": "security_service",
    "LEGAL_HOLD_RECORD": "legal_service",
    BACKUP: "backup_service",
    FLOW: "integration_service",
}

# (finding, remediation, verification) for each required action; RETAIN only verifies the record is still there.
Ops = Tuple[Optional[str], Optional[str], str]
ACTION_OPS: Dict[str, Ops] = {
    "DELETE": ("REPORT_REMAINING_RECORD", "DELETE_RECORD", "VERIFY_RECORD_ABSENT"),
    "REDACT": ("REPORT_EXPOSED_PII", "REDACT_RECORD", "VERIFY_RECORD_REDACTED"),
    "ANONYMIZE": ("REPORT_EXPOSED_PII", "ANONYMIZE_RECORD", "VERIFY_RECORD_ANONYMIZED"),
    "RETAIN": (None, None, "VERIFY_RECORD_PRESENT"),
}
FLOW_OPS: Ops = ("REPORT_ACTIVE_DATA_FLOW", "DISABLE_DATA_FLOW", "VERIFY_DATA_FLOW_DISABLED")
RESTORE_OPS: Ops = ("REPORT_RESTORE_RISK", "BLOCK_RESTORE", "VERIFY_RESTORE_BLOCKED")


def load_rules(path: Path) -> Dict[str, str]:
    """data_category -> required_action (DELETE, REDACT, ANONYMIZE or RETAIN)."""
    with Path(path).open("r", encoding="utf-8-sig") as f:
        return {r["data_category"]: r["required_action"].strip().upper() for r in csv.DictReader(f)}


def operations(category: str, rules: Dict[str, str]) -> Ops:
    if category == FLOW:
        return FLOW_OPS
    if category == BACKUP:
        return RESTORE_OPS
    return ACTION_OPS[rules.get(category, "DELETE")]


def is_violation(category: str, state: str, rules: Dict[str, str]) -> bool:
    """True when the state at the cutoff breaks the category's rule."""
    if category in (FLOW, BACKUP):
        return state == "ACTIVE"
    return rules.get(category, "DELETE") != "RETAIN" and state == "PRESENT"


def is_retained(category: str, rules: Dict[str, str]) -> bool:
    return category != BACKUP and rules.get(category) == "RETAIN"
