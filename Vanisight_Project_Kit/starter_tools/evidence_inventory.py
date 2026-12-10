#!/usr/bin/env python3
"""Inventory manifest-listed evidence files and report file availability/type.

Run from the challenge repository root:
  python starter_tools/evidence_inventory.py --dataset dataset

This utility does not parse or interpret evidence; it helps make ingestion completeness visible.
"""
from __future__ import annotations
import argparse
import csv
from collections import Counter
from pathlib import Path


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dataset", type=Path, default=Path("dataset"))
    args = p.parse_args()
    manifest = args.dataset / "evidence_files.csv"
    if not manifest.exists():
        p.error(f"Missing manifest: {manifest}")
    with manifest.open("r", encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    missing = []
    extensions: Counter[str] = Counter()
    for row in rows:
        rel = row.get("file_path", "")
        path = args.dataset / rel
        ext = path.suffix.lower() or "[no extension]"
        extensions[ext] += 1
        if not path.is_file():
            missing.append((row.get("file_id", ""), rel))
    print(f"Manifest rows: {len(rows)}")
    print("File types:")
    for ext, count in sorted(extensions.items()):
        print(f"  {ext}: {count}")
    print(f"Missing files: {len(missing)}")
    for file_id, rel in missing:
        print(f"  {file_id}: {rel}")
    return 1 if missing else 0


if __name__ == "__main__":
    raise SystemExit(main())
