from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
import re
from typing import Any, Dict, List, Optional, Set, Tuple

from code.identity.resolver import IdentityRecord
from code.ingestion.parsers import Observation
from code.policy import rules as policy

# Fallback when the evidence does not state a category: infer it from the resource ID.
PREFIX_CATEGORY = [
    ("search", "SEARCH_INDEX_ENTRY"), ("analytics", "ANALYTICS_PROFILE"), ("support", "SUPPORT_MESSAGE"),
    ("data_flow", policy.FLOW), ("backup", policy.BACKUP), ("export", "USER_EXPORT"),
    ("tombstone", "ACCOUNT_TOMBSTONE"), ("audit_record", "SECURITY_AUDIT_LOG"), ("legal_hold", "LEGAL_HOLD_RECORD"),
    ("marketing", "MARKETING_PROFILE"), ("account", "USER_PROFILE"),
]


def evidence_category(obs: List[Observation], known: Set[str]) -> Optional[str]:
    """A category the evidence itself states: a rule category name, an attachments collection, or an attached document."""
    for o in obs:
        if o.data_category in known:
            return o.data_category
    for o in obs:
        collection = str((o.details or {}).get("collection_name", "") if isinstance(o.details, dict) else "")
        if o.resource_id.startswith("support_") and (
            "attachment" in o.data_category or "attachment" in collection or o.source_type == "pdf"
        ):
            return "SUPPORT_ATTACHMENT"
    return None


@dataclass
class ResourceState:
    system_id: str
    resource_id: str
    category: str
    state: str  # PRESENT, ABSENT, ANONYMIZED, REDACTED, ACTIVE, DISABLED, BLOCKED
    is_violation: bool
    evidence_id: str
    observation: Optional[Observation] = None


class TemporalAnalyzer:
    """Analyzes evidence and reconstructs per-resource states at audit_at cutoff."""

    def __init__(self, observations: List[Observation], activities: List[Dict[str, str]],
                 file_captured: Optional[Dict[str, str]] = None, rules: Optional[Dict[str, str]] = None,
                 profile_snapshots: Optional[Dict[str, str]] = None):
        self.observations = observations
        self.rules = rules or {}
        self.profile_snapshots = profile_snapshots or {}
        self.known_categories = set(self.rules) | {policy.FLOW, policy.BACKUP}
        self.activities = activities
        self.file_captured = file_captured or {}

        # Index observations by resource_id
        self.obs_by_res: Dict[str, List[Observation]] = {}
        # Index observations by subject_ref
        self.obs_by_ref: Dict[str, List[Observation]] = {}
        for o in observations:
            self.obs_by_res.setdefault(o.resource_id, []).append(o)
            for ref in o.subject_refs:
                self.obs_by_ref.setdefault(ref, []).append(o)

        self.worker_acts = [a for a in activities if a.get("source_system") == "deletion_worker"]

    def _known_by(self, o: Observation, audit_at: str) -> bool:
        """Both the file's capture time and the observation's own time are on or before the cutoff."""
        return (o.file_captured_at or self.file_captured.get(o.evidence_id, o.captured_at)) <= audit_at \
            and o.captured_at <= audit_at

    def absence_evidence(self, audit_at: str) -> str:
        """The capture that shows an account had no record at audit_at; never one captured after it.

        Candidates are full captures of the customer-profile store taken on or before the cutoff. Captures made to
        assure the account store (an account replica capture, a records-assurance bundle) take precedence over
        general data inventories; the latest one wins. Empty when no such capture exists.
        """
        captured = [(self.file_captured.get(fid, ""), fid, origin) for fid, origin in self.profile_snapshots.items()]
        eligible = sorted(c for c in captured if c[0] and c[0] <= audit_at)
        assurance = [c for c in eligible if "assurance" in c[2] or "account" in c[2]]
        best = (assurance or eligible)
        return best[-1][1] if best else ""

    @staticmethod
    def aliases(user: IdentityRecord) -> Set[str]:
        return {user.user_id} | user.all_emails | user.all_phones | user.all_hashes

    def assign_accounts(self, requests: List[Tuple[str, IdentityRecord, str]]) -> Dict[str, str]:
        """Pair deletion requests with the worker's account deletes by deduction, never by choice.

        requests: (case_id, person, reported_at) for every request that authorises deletion. The worker deletes
        several people's accounts in one batch, from 2.5 h before to 1 h after a report. A request whose evidence
        already names an account takes it; the rest are paired only by elimination.
        """
        deletes = [
            (datetime.fromisoformat(a["event_time"].replace("Z", "+00:00")), a["resource_id"])
            for a in self.worker_acts
            if a.get("event_type") == "DELETE_RECORD" and a.get("resource_id", "").startswith("account_")
        ]
        assigned: Dict[str, str] = {}
        candidates: Dict[str, Set[str]] = {}
        for case_id, user, reported_at in requests:
            aliases = self.aliases(user)
            linked = sorted({o.resource_id for ref in aliases for o in self.obs_by_ref.get(ref, [])
                             if o.resource_id.startswith("account_")})
            if linked:
                assigned[case_id] = linked[0]
            elif reported_at:
                rep = datetime.fromisoformat(reported_at.replace("Z", "+00:00"))
                candidates[case_id] = {rid for t, rid in deletes if -3600 <= (rep - t).total_seconds() <= 9000}

        # Elimination: repeatedly pair a request whose candidates have shrunk to one account that no other open
        # request could own; in that group exactly one account and one request are left. Batches where several
        # requests share several accounts with nothing to tell them apart stay unassigned.
        changed = True
        while changed:
            changed = False
            taken = set(assigned.values())
            open_sets = {c: cands - taken for c, cands in candidates.items() if c not in assigned}
            claims: Dict[str, int] = {}
            for cands in open_sets.values():
                for rid in cands:
                    claims[rid] = claims.get(rid, 0) + 1
            for case_id in sorted(open_sets):
                cands = open_sets[case_id]
                if len(cands) == 1 and claims[next(iter(cands))] == 1:
                    assigned[case_id] = next(iter(cands))
                    changed = True
        return {c: a for c, a in assigned.items() if c in candidates}

    def analyze_case(
        self,
        user: IdentityRecord,
        audit_at: str,
        reported_at: str,
        requested_at: str,
        assigned_account: Optional[str] = None
    ) -> List[ResourceState]:
        uid = user.user_id
        all_aliases = {uid} | user.all_emails | user.all_phones | user.all_hashes

        # 1. Discover Candidate Resources
        candidate_res: Set[str] = set()

        # Direct alias match from observations. A resource first seen after the cutoff gets no state from that
        # evidence: below, only a retained record can enter the plan without pre-cutoff evidence, as a check.
        for ref in all_aliases:
            for o in self.obs_by_ref.get(ref, []):
                if o.resource_id.startswith("object_") and not any(r in all_aliases for r in o.subject_refs):
                    continue
                candidate_res.add(o.resource_id)

        # Worker activities around reported_at
        acc_candidates: List[str] = []
        if reported_at:
            rep_dt = datetime.fromisoformat(reported_at.replace("Z", "+00:00"))
            matched_acts = []
            for a in self.worker_acts:
                adt = datetime.fromisoformat(a["event_time"].replace("Z", "+00:00"))
                diff = (rep_dt - adt).total_seconds()
                if 0 <= diff <= 9000:
                    matched_acts.append((diff, a))

            # Match activities containing aliases in details
            for diff, a in matched_acts:
                det = a.get("details", "")
                if any(alias in det for alias in all_aliases):
                    candidate_res.add(a["resource_id"])

            # Primary account from DELETE_RECORD in window
            delete_acts = [a for diff, a in matched_acts if a.get("event_type") == "DELETE_RECORD" and a.get("resource_id", "").startswith("account_")]
            if delete_acts:
                linked = None
                for a in delete_acts:
                    rid = a["resource_id"]
                    for o in self.obs_by_res.get(rid, []):
                        if any(ref in all_aliases for ref in o.subject_refs):
                            linked = rid
                            break
                    if linked:
                        break
                # The worker batches several people's deletes; an unlinked one is used only when assign_accounts
                # has tied it to this request by elimination.
                if linked:
                    acc_candidates.append(linked)
            if not acc_candidates and assigned_account:
                acc_candidates.append(assigned_account)

            # Also check other worker operations in window
            for diff, a in matched_acts:
                rid = a["resource_id"]
                if a["event_type"] in ("ANONYMIZE_RECORD", "REDACT_RECORD", "BLOCK_RESTORE", "DISABLE_DATA_FLOW"):
                    for o in self.obs_by_res.get(rid, []):
                        if any(ref in all_aliases for ref in o.subject_refs):
                            candidate_res.add(rid)

        if acc_candidates:
            candidate_res.add(acc_candidates[0])

        # Ensure single primary account per user
        accounts = [r for r in candidate_res if r.startswith("account_")]
        if len(accounts) > 1:
            # Sets have no stable order, so pick explicitly: the delete-window account, else an account whose
            # evidence names this person, else the lowest ID.
            linked = sorted(
                a for a in accounts
                if any(ref in all_aliases for o in self.obs_by_res.get(a, []) for ref in o.subject_refs)
            )
            best_acc = acc_candidates[0] if acc_candidates else (linked or sorted(accounts))[0]
            for a in accounts:
                if a != best_acc:
                    candidate_res.remove(a)

        # 2. Reconstruct State at <= audit_at
        results: List[ResourceState] = []
        for rid in sorted(candidate_res):
            obs_list = self.obs_by_res.get(rid, [])
            valid_obs = [o for o in obs_list if self._known_by(o, audit_at)]

            valid_obs.sort(key=lambda o: (o.observed_at, o.captured_at), reverse=True)
            stated_cat = evidence_category(valid_obs, self.known_categories) or next(
                (c for key, c in PREFIX_CATEGORY if key in rid), None)
            cat = stated_cat or "USER_PROFILE"
            # An unrecognised resource keeps the system its evidence reports.
            reported_sys = valid_obs[0].system_id if valid_obs and valid_obs[0].system_id else "account_service"
            sys_id = policy.CATEGORY_SYSTEM.get(cat, reported_sys) if stated_cat else reported_sys

            if not valid_obs:
                if policy.is_retained(cat, self.rules):
                    results.append(ResourceState(
                        system_id=sys_id,
                        resource_id=rid,
                        category=cat,
                        state="PRESENT",
                        is_violation=False,
                        evidence_id=""
                    ))
                elif rid.startswith("account_"):
                    eid = self.absence_evidence(audit_at)
                    results.append(ResourceState(
                        system_id=sys_id,
                        resource_id=rid,
                        category=cat,
                        state="ABSENT",
                        is_violation=False,
                        evidence_id=eid
                    ))
                continue

            best_obs = valid_obs[0]
            state = best_obs.observed_state
            results.append(ResourceState(
                system_id=sys_id,
                resource_id=rid,
                category=cat,
                state=state,
                is_violation=policy.is_violation(cat, state, self.rules),
                evidence_id=best_obs.evidence_id,
                observation=best_obs
            ))

        return results

