#!/usr/bin/env python3
"""Vanisight Main Execution Engine & Autonomous Audit Agent Entry Point.

Audits deletion requests against historical identity data, system activity,
and temporal evidence across multiple formats to produce a deterministic output.csv.
"""
from __future__ import annotations

import argparse
import csv
from datetime import datetime
import os
from pathlib import Path
import sys
import time

# Ensure repo root is on sys.path
REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
sys.modules.pop("code", None)

from code.agent.audit_agent import DeletionAuditAgent
from code.output.serializer import OutputSerializer


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Vanisight Autonomous Deletion Audit Agent")
    parser.add_argument(
        "--dataset",
        type=Path,
        default=REPO_ROOT / "dataset",
        help="Path to the challenge dataset directory",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=REPO_ROOT / "output.csv",
        help="Path for generated output.csv",
    )
    parser.add_argument(
        "--requests",
        type=str,
        default="deletion_requests.csv",
        help="Requests CSV file name (e.g. deletion_requests.csv or sample_deletion_requests.csv)",
    )
    return parser.parse_args()


def run_pipeline(dataset_dir: Path, output_path: Path, requests_file: str = "deletion_requests.csv") -> int:
    t0 = time.time()
    dataset_dir = Path(dataset_dir).resolve()
    output_path = Path(output_path).resolve()

    print(f"=== Vanisight Autonomous Deletion Audit Agent ===")
    print(f"Dataset:  {dataset_dir}")
    print(f"Requests: {requests_file}")
    print(f"Output:   {output_path}")

    # 1. Initialize Autonomous Agent
    agent = DeletionAuditAgent(dataset_dir)
    print("\n[1/3] Agent Perception: Ingesting multi-modal evidence and resolving identity graphs...")
    agent.perceive(verbose=True)

    # 2. Execute Autonomous Audit
    requests_path = dataset_dir / requests_file if not Path(requests_file).is_absolute() else Path(requests_file)
    if not requests_path.exists():
        print(f"ERROR: requests file not found at {requests_path}", file=sys.stderr)
        return 1

    print(f"[2/3] Agent Deliberation: Executing temporal audits and policy action planning...")
    results = agent.run_full_audit(requests_file=requests_path, verbose=False)

    status_counts = {"COMPLETE": 0, "INCOMPLETE": 0, "NOT_APPLICABLE": 0}
    for _, status, _ in results:
        status_counts[status] = status_counts.get(status, 0) + 1

    # 3. Serialization and Validation
    print(f"[3/3] Serializing {len(results)} rows to {output_path}...")
    saved_count = OutputSerializer.serialize_and_save(results, output_path)

    elapsed = time.time() - t0
    print(f"\nAudit complete in {elapsed:.2f}s:")
    print(f"  Total Requests:  {saved_count}")
    print(f"  COMPLETE:        {status_counts.get('COMPLETE', 0)}")
    print(f"  INCOMPLETE:      {status_counts.get('INCOMPLETE', 0)}")
    print(f"  NOT_APPLICABLE:  {status_counts.get('NOT_APPLICABLE', 0)}")
    return 0


def main() -> int:
    args = parse_args()
    return run_pipeline(args.dataset, args.output, args.requests)


if __name__ == "__main__":
    raise SystemExit(main())
