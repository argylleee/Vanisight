#!/usr/bin/env python3
"""Print one case's audit trace and ordered plan from the terminal.

Run from the repository root:  python code/inspect_case.py case_131
"""
import sys
from pathlib import Path
import csv
import json

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))
sys.modules.pop("code", None)

from code.agent.audit_agent import DeletionAuditAgent

def inspect(case_id: str = "case_33"):
    dataset_dir = REPO_ROOT / "dataset"
    agent = DeletionAuditAgent(dataset_dir)
    agent.perceive(verbose=True)

    target_req = None
    with open(dataset_dir / "deletion_requests.csv", "r", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            if row["case_id"] == case_id:
                target_req = row
                break

    if not target_req:
        print(f"Case {case_id} not found in deletion_requests.csv")
        return

    status, steps, trace = agent.audit_case(target_req)

    print("=" * 80)
    print(f"VANISIGHT AUTONOMOUS AGENT HEADLESS AUDIT: {trace.case_id}")
    print("=" * 80)
    print(f"User Identifier:         {trace.user_id} ({trace.email_masked})")
    print(f"Audited Status:          {status}")
    print(f"Intent Classification:   {trace.intent_classification}")
    print()
    print("--- 1. AGENT COGNITIVE DELIBERATION ---")
    print(trace.decision_rationale)
    print()
    print("--- 2. IDENTITY GRAPH RESOLUTION ---")
    print(trace.identity_summary)
    print()
    print("--- 3. TEMPORAL BOUNDARY HORIZON ---")
    print(trace.temporal_summary)
    print()
    print("--- 4. RESURRECTION & DATA FLOW RISK ---")
    print(trace.resurrection_risk_summary)
    print()
    print(f"--- 5. COMPILED 3-PHASE REMEDIATION PLAN ({len(steps)} steps) ---")
    for i, step in enumerate(steps, 1):
        phase = step["phase"]
        op = step["operation"]
        sys_id = step["system_id"]
        res_id = step["resource_id"]
        state = step["state"]
        ev_id = step["evidence_id"]
        print(f"[{i:02d}] {phase:<12} | {op:<28} | {sys_id:<18} | {res_id:<20} | {state:<10} | Ev: {ev_id or '(proposed)'}")
    print("=" * 80)

if __name__ == "__main__":
    cid = sys.argv[1] if len(sys.argv) > 1 else "case_33"
    inspect(cid)
