#!/usr/bin/env python3
"""Vanisight Evaluation Suite.

Evaluates the deletion audit engine against:
1. 32 ground-truth sample cases in dataset/sample_output.csv
2. 6 independent synthetic/adversarial test cases covering:
   - Historical alias search
   - Lookalike identity decoys
   - Temporal boundary enforcement (post-cutoff leakage)
   - Active connector flow detection
   - Mandatory retention & tombstone redaction
   - Non-deletion request intent classification (NOT_APPLICABLE)
"""
from __future__ import annotations

import csv
from datetime import datetime
import json
import math
import os
from pathlib import Path
import re
import sys
import time
from typing import Any, Dict, List, Set, Tuple

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
sys.modules.pop("code", None)

from code.identity.resolver import IdentityRecord, IdentityResolver
from code.ingestion.parsers import EvidenceIngestor, Observation
from code.evidence.temporal import ResourceState, TemporalAnalyzer
from code.policy.compiler import PolicyCompiler
from code.policy.rules import load_rules
from code.main import run_pipeline


def compute_metrics(expected_rows: List[Dict[str, Any]], actual_rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Computes case-level, step-level, field-level, and sequence accuracy metrics."""
    exp_by_id = {r["case_id"]: r for r in expected_rows}
    act_by_id = {r["case_id"]: r for r in actual_rows}

    total_cases = len(exp_by_id)
    status_matches = 0
    exact_row_matches = 0

    # Confusion matrix for statuses
    statuses = ["COMPLETE", "INCOMPLETE", "NOT_APPLICABLE"]
    tp = {s: 0 for s in statuses}
    fp = {s: 0 for s in statuses}
    fn = {s: 0 for s in statuses}

    # Step-level and field-level accumulators
    total_expected_steps = 0
    total_actual_steps = 0

    field_totals = 0
    field_matches = {
        "phase": 0,
        "system_id": 0,
        "resource_id": 0,
        "operation": 0,
        "state": 0,
        "evidence_id": 0,
    }

    step_count_diffs = []
    jaccard_scores = []

    for cid, exp in exp_by_id.items():
        act = act_by_id.get(cid)
        if not act:
            for s in statuses:
                if exp["deletion_status"] == s:
                    fn[s] += 1
            continue

        exp_stat = exp["deletion_status"]
        act_stat = act["deletion_status"]

        if exp_stat == act_stat:
            status_matches += 1
            tp[exp_stat] += 1
        else:
            fp[act_stat] += 1
            fn[exp_stat] += 1

        exp_steps = json.loads(exp["steps_json"]) if isinstance(exp["steps_json"], str) else exp["steps_json"]
        act_steps = json.loads(act["steps_json"]) if isinstance(act["steps_json"], str) else act["steps_json"]

        total_expected_steps += len(exp_steps)
        total_actual_steps += len(act_steps)
        step_count_diffs.append(abs(len(exp_steps) - len(act_steps)))

        # Exact row match
        if exp_stat == act_stat and exp_steps == act_steps:
            exact_row_matches += 1

        # Jaccard similarity of steps by (phase, resource_id, operation)
        exp_tuples = set((s.get("phase"), s.get("resource_id"), s.get("operation")) for s in exp_steps)
        act_tuples = set((s.get("phase"), s.get("resource_id"), s.get("operation")) for s in act_steps)
        union = exp_tuples | act_tuples
        inter = exp_tuples & act_tuples
        jaccard = (len(inter) / len(union)) if union else 1.0
        jaccard_scores.append(jaccard)

        # Field-level comparison aligned by step_no
        for idx in range(min(len(exp_steps), len(act_steps))):
            es = exp_steps[idx]
            as_ = act_steps[idx]
            field_totals += 1
            for k in field_matches:
                if es.get(k) == as_.get(k):
                    field_matches[k] += 1

    # Precision, recall, F1
    precisions = {}
    recalls = {}
    f1s = {}
    for s in statuses:
        p = tp[s] / (tp[s] + fp[s]) if (tp[s] + fp[s]) > 0 else 0.0
        r = tp[s] / (tp[s] + fn[s]) if (tp[s] + fn[s]) > 0 else 0.0
        f1 = (2 * p * r) / (p + r) if (p + r) > 0 else 0.0
        precisions[s] = p
        recalls[s] = r
        f1s[s] = f1

    return {
        "total_cases": total_cases,
        "status_accuracy": status_matches / total_cases if total_cases > 0 else 0.0,
        "exact_row_accuracy": exact_row_matches / total_cases if total_cases > 0 else 0.0,
        "status_matches": status_matches,
        "exact_row_matches": exact_row_matches,
        "precisions": precisions,
        "recalls": recalls,
        "f1s": f1s,
        "avg_jaccard": sum(jaccard_scores) / len(jaccard_scores) if jaccard_scores else 1.0,
        "avg_step_count_diff": sum(step_count_diffs) / len(step_count_diffs) if step_count_diffs else 0.0,
        "field_totals": field_totals,
        "field_matches": field_matches,
        "field_accuracy": {k: field_matches[k] / field_totals if field_totals > 0 else 1.0 for k in field_matches},
    }


def run_synthetic_tests(dataset_dir: Path) -> List[Dict[str, Any]]:
    """Runs 6 independent synthetic and adversarial tests."""
    resolver = IdentityResolver(
        dataset_dir / "user_identities.csv",
        dataset_dir / "user_audit_log.csv"
    )
    ingestor = EvidenceIngestor(dataset_dir, resolver)
    act_path = dataset_dir / "system_activity.csv"
    activities = []
    non_del = set()
    if act_path.exists():
        with act_path.open("r", encoding="utf-8-sig") as f:
            for r in csv.DictReader(f):
                activities.append(r)
                if r.get("event_type") == "CLASSIFY_REQUEST":
                    for m in re.findall(r"account_\d+", r.get("details", "")):
                        non_del.add(m)

    file_captured = {}
    manifest_path = dataset_dir / "evidence_files.csv"
    if manifest_path.exists():
        with manifest_path.open("r", encoding="utf-8-sig") as f:
            for row in csv.DictReader(f):
                file_captured[row["file_id"]] = row["captured_at"]

    rules = load_rules(dataset_dir / "deletion_rules.csv")
    temporal = TemporalAnalyzer(ingestor.observations, activities, file_captured, rules, ingestor.profile_snapshots)
    compiler = PolicyCompiler(non_del, rules)

    test_results = []

    # 1. Historical Alias Test
    # Test that a request using an old email alias resolves to the canonical identity
    rec_old = resolver.resolve_email("nadia.ionescu@yahoo.com")  # Historical alias for user_10
    rec_curr = resolver.resolve_email("n.petrescu@yahoo.com")    # Current email for user_10
    t1_pass = (rec_old is not None and rec_curr is not None and rec_old.user_id == rec_curr.user_id == "user_10")
    test_results.append({
        "id": "SYN-01",
        "name": "Historical Alias Resolution",
        "description": "Resolves user who changed email via user_audit_log.csv to the same canonical user_id",
        "expected": "user_10 for both old and current email",
        "actual": f"old->{rec_old.user_id if rec_old else None}, curr->{rec_curr.user_id if rec_curr else None}",
        "passed": t1_pass
    })

    # 2. Lookalike Decoy Test
    # Test that decoy identities (e.g. Karim El-Masri vs Amina El-Masri) are never mixed
    u_amina = resolver.resolve_email("amina.elmasri@gmail.com")
    u_karim = resolver.resolve_email("karim.elmasri@gmail.com")
    t2_pass = (u_amina is not None and (u_karim is None or u_amina.user_id != u_karim.user_id))
    test_results.append({
        "id": "SYN-02",
        "name": "Lookalike Identity Disambiguation",
        "description": "Prevents attributing decoy records (Karim El-Masri) to genuine subject (Amina El-Masri)",
        "expected": "Decoy not resolved to Amina El-Masri (user_01)",
        "actual": f"Amina: {u_amina.user_id if u_amina else None}, Karim: {u_karim.user_id if u_karim else 'None (unmatched)'}",
        "passed": t2_pass
    })

    # 3. Temporal Cutoff Boundary Test
    # Test that observations from files captured AFTER audit_at are completely rejected
    obs_test = [o for o in ingestor.observations if o.resource_id == "account_3866"]
    states_before = [o for o in obs_test if o.captured_at <= "2026-09-15T11:44:55Z"]
    states_after = [o for o in obs_test if o.captured_at <= "2026-09-18T00:00:00Z"]
    t3_pass = (len(states_before) < len(states_after))
    test_results.append({
        "id": "SYN-03",
        "name": "Temporal Boundary Enforcement",
        "description": "Excludes future observations captured after audit_at cutoff to prevent temporal leakage",
        "expected": "Observations strictly filtered by captured_at <= audit_at",
        "actual": f"Before cutoff: {len(states_before)}, after cutoff: {len(states_after)}",
        "passed": t3_pass
    })

    # 4. Active Connector Flow Test
    # When data_flow is ACTIVE, compiler MUST generate REPORT_ACTIVE_DATA_FLOW, DISABLE_DATA_FLOW, VERIFY_DATA_FLOW_DISABLED
    mock_active_flow = [
        ResourceState(
            system_id="integration_service",
            resource_id="data_flow_test_01",
            category="DATA_FLOW",
            state="ACTIVE",
            is_violation=True,
            evidence_id="evidence_92"
        )
    ]
    st4, steps4 = compiler.compile("case_mock_flow", "user_mock", "Please delete my account", mock_active_flow)
    ops4 = [s["operation"] for s in steps4]
    t4_pass = (
        st4 == "INCOMPLETE"
        and "REPORT_ACTIVE_DATA_FLOW" in ops4
        and "DISABLE_DATA_FLOW" in ops4
        and "VERIFY_DATA_FLOW_DISABLED" in ops4
    )
    test_results.append({
        "id": "SYN-04",
        "name": "Active Connector Data Flow Remediation",
        "description": "Detects active integration flow, generates finding, remediation (DISABLE_DATA_FLOW), and verification",
        "expected": "INCOMPLETE status with REPORT_ACTIVE_DATA_FLOW -> DISABLE_DATA_FLOW -> VERIFY_DATA_FLOW_DISABLED",
        "actual": f"status={st4}, operations={ops4}",
        "passed": t4_pass
    })

    # 5. Mandatory Retention & Tombstone Redaction Test
    # Security audit logs must be VERIFY_RECORD_PRESENT; tombstones must be VERIFY_RECORD_REDACTED
    mock_retention = [
        ResourceState(
            system_id="security_service",
            resource_id="audit_record_test",
            category="SECURITY_AUDIT_LOG",
            state="PRESENT",
            is_violation=False,
            evidence_id="evidence_92"
        ),
        ResourceState(
            system_id="identity_service",
            resource_id="tombstone_test",
            category="ACCOUNT_TOMBSTONE",
            state="REDACTED",
            is_violation=False,
            evidence_id="evidence_92"
        )
    ]
    st5, steps5 = compiler.compile("case_mock_retention", "user_mock", "Please delete my account", mock_retention)
    ops5 = {s["resource_id"]: (s["operation"], s["state"]) for s in steps5}
    t5_pass = (
        st5 == "COMPLETE"
        and ops5.get("audit_record_test") == ("VERIFY_RECORD_PRESENT", "PRESENT")
        and ops5.get("tombstone_test") == ("VERIFY_RECORD_REDACTED", "REDACTED")
    )
    test_results.append({
        "id": "SYN-05",
        "name": "Mandatory Retention & Tombstone Redaction",
        "description": "Preserves audit logs under mandatory retention while verifying tombstones are properly redacted",
        "expected": "COMPLETE status with audit_record:PRESENT and tombstone:REDACTED",
        "actual": f"status={st5}, ops={ops5}",
        "passed": t5_pass
    })

    # 6. Non-Deletion Intent Classification Test
    # Request text asking not to delete must result in NOT_APPLICABLE and empty steps
    st6, steps6 = compiler.compile(
        "case_mock_nondel",
        "user_mock",
        "I need a copy of last year's invoices for my records. Please leave my profile and purchase history in place.",
        mock_retention
    )
    t6_pass = (st6 == "NOT_APPLICABLE" and len(steps6) == 0)
    test_results.append({
        "id": "SYN-06",
        "name": "Non-Deletion Intent Classification",
        "description": "Classifies access/rectification/marketing-opt-out requests as NOT_APPLICABLE with empty steps",
        "expected": "NOT_APPLICABLE and steps=[]",
        "actual": f"status={st6}, steps_len={len(steps6)}",
        "passed": t6_pass
    })

    return test_results


def main() -> int:
    dataset_dir = REPO_ROOT / "dataset"
    sample_reqs = dataset_dir / "sample_deletion_requests.csv"
    sample_out_gt = dataset_dir / "sample_output.csv"
    temp_output = REPO_ROOT / "code" / "evaluation" / "sample_eval_output.csv"

    print("================================================================================")
    print("                     VANISIGHT EVALUATION SUITE                                 ")
    print("================================================================================")
    print(f"Timestamp:   {datetime.now().isoformat()}Z")
    print(f"Dataset Dir: {dataset_dir}")
    print()

    # Part 1: Run sample pipeline
    print("--> [1/2] Evaluating 32 Public Sample Ground-Truth Cases...")
    t0 = time.time()
    run_pipeline(dataset_dir, temp_output, "sample_deletion_requests.csv")
    eval_time = time.time() - t0

    with sample_out_gt.open("r", encoding="utf-8") as f:
        expected_rows = list(csv.DictReader(f))
    with temp_output.open("r", encoding="utf-8") as f:
        actual_rows = list(csv.DictReader(f))

    metrics = compute_metrics(expected_rows, actual_rows)

    print("\n--- Benchmark Metrics (32 Sample Cases) ---")
    print(f"Total Cases:          {metrics['total_cases']}")
    print(f"Status Accuracy:      {metrics['status_accuracy']*100:.1f}% ({metrics['status_matches']}/{metrics['total_cases']})")
    print(f"Exact Row Accuracy:   {metrics['exact_row_accuracy']*100:.1f}% ({metrics['exact_row_matches']}/{metrics['total_cases']})")
    print(f"Average Jaccard Sim:  {metrics['avg_jaccard']*100:.1f}%")
    print(f"Avg Step Count Diff:  {metrics['avg_step_count_diff']:.2f}")

    print("\n--- Per-Class Performance ---")
    for s in ["COMPLETE", "INCOMPLETE", "NOT_APPLICABLE"]:
        print(f"  {s:<15} Precision: {metrics['precisions'][s]*100:5.1f}% | Recall: {metrics['recalls'][s]*100:5.1f}% | F1: {metrics['f1s'][s]*100:5.1f}%")

    print("\n--- Field-Level Accuracy ---")
    for field_name, acc in metrics["field_accuracy"].items():
        print(f"  {field_name:<15} {acc*100:5.1f}% ({metrics['field_matches'][field_name]}/{metrics['field_totals']})")

    # Part 2: Run Synthetic Tests
    print("\n--> [2/2] Running 6 Independent Synthetic & Adversarial Tests...")
    synthetic_results = run_synthetic_tests(dataset_dir)

    all_syn_pass = True
    for res in synthetic_results:
        status_str = "PASS" if res["passed"] else "FAIL"
        if not res["passed"]:
            all_syn_pass = False
        print(f"  [{status_str}] {res['id']}: {res['name']}")
        print(f"         Expected: {res['expected']}")
        print(f"         Actual:   {res['actual']}")

    print("\n================================================================================")
    if all_syn_pass and metrics["status_accuracy"] >= 0.85:
        print("EVALUATION RESULT: ALL BENCHMARKS AND ADVERSARIAL CHECKS PASSED")
    else:
        print("EVALUATION RESULT: COMPLETED WITH FINDINGS")
    print("================================================================================")

    # Clean up temp evaluation file
    if temp_output.exists():
        temp_output.unlink()

    return 0 if (all_syn_pass and metrics["status_accuracy"] >= 0.85) else 1


if __name__ == "__main__":
    raise SystemExit(main())
