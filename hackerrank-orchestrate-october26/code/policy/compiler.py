from typing import TYPE_CHECKING, Any, Dict, List, Optional, Tuple

from code.policy.rules import operations

if TYPE_CHECKING:  # type-only: temporal imports code.policy.rules, so a runtime import here would be circular
    from code.evidence.temporal import ResourceState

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


def sort_key(step: Dict[str, Any]) -> Tuple[Any, ...]:
    op = step.get("operation", "")
    return (
        PHASE_ORDER.get(step.get("phase", ""), 999),
        OPERATION_ORDER.get(op, 999),
        str(step.get("system_id", "")),
        str(step.get("resource_id", "")),
    )


class PolicyCompiler:
    """Compiles resource states and deletion rules into ordered output steps."""

    def __init__(self, non_deletion_accounts: Optional[set] = None, rules: Optional[Dict[str, str]] = None):
        self.non_deletion_accounts = non_deletion_accounts or set()
        self.rules = rules or {}

    NON_DELETION_PHRASES = (
        "do not delete", "do not close", "don't delete", "keep my account", "keep the account",
        "leave the account active", "leave my profile", "not asking for deletion", "only update",
        "download a copy of my invoices", "portable copy of my invoices", "opt out of marketing",
        "marketing lists only", "information request", "continue using the service",
        "without removing any of my records", "reset my password",
    )

    def is_non_deletion(self, user_id: str, request_text: str, resource_ids: List[str]) -> bool:
        """The request does not authorise deletion: intake classified it so, or its words ask for something else."""
        req_lower = (request_text or "").lower()
        return (
            user_id in self.non_deletion_accounts
            or any(rid in self.non_deletion_accounts for rid in resource_ids)
            or any(phrase in req_lower for phrase in self.NON_DELETION_PHRASES)
        )

    def compile(
        self,
        case_id: str,
        user_id: str,
        request_text: str,
        resource_states: List["ResourceState"]
    ) -> Tuple[str, List[Dict[str, Any]]]:
        if self.is_non_deletion(user_id, request_text, [r.resource_id for r in resource_states]):
            return "NOT_APPLICABLE", []

        # Check if any violation
        violations = [r for r in resource_states if r.is_violation]
        status = "INCOMPLETE" if violations else "COMPLETE"

        raw_steps: List[Dict[str, Any]] = []

        def add(phase: str, r: "ResourceState", op: str, evidence_id: str) -> None:
            raw_steps.append({"phase": phase, "system_id": r.system_id, "resource_id": r.resource_id,
                              "operation": op, "state": OP_STATE[op], "evidence_id": evidence_id})

        # The operations for each resource come from deletion_rules.csv via its category.
        if status == "COMPLETE":
            # A COMPLETE check must cite evidence from before the cutoff; a record without any proves nothing yet.
            for r in resource_states:
                if r.evidence_id:
                    add("VERIFICATION", r, operations(r.category, self.rules)[2], r.evidence_id)
        else:
            for r in violations:
                finding, remediation, _ = operations(r.category, self.rules)
                add("FINDING", r, finding, r.evidence_id)
                add("REMEDIATION", r, remediation, "")
            for r in resource_states:
                add("VERIFICATION", r, operations(r.category, self.rules)[2], "")

        # Sort steps by required contract order
        sorted_steps = sorted(raw_steps, key=sort_key)

        # Assign consecutive step_no starting at 1
        final_steps = []
        for idx, s in enumerate(sorted_steps, start=1):
            step_obj = {
                "step_no": idx,
                "phase": s["phase"],
                "system_id": s["system_id"],
                "resource_id": s["resource_id"],
                "operation": s["operation"],
                "state": s["state"],
                "evidence_id": s["evidence_id"]
            }
            final_steps.append(step_obj)

        return status, final_steps
