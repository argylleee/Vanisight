#!/usr/bin/env python3
"""Install Vanisight documentation and report templates into the challenge repo.

This does not implement the audit engine, create output.csv, or fabricate log.txt.
It preserves any existing target file unless --force is explicitly supplied.

Example (run from anywhere):
  python /path/to/Vanisight_Project_Kit/starter_tools/prepare_workspace.py \
    --repo-root /path/to/hackerrank-orchestrate-october26
"""
from __future__ import annotations

import argparse
import shutil
from pathlib import Path


def copy_file(src: Path, dst: Path, force: bool, actions: list[str]) -> None:
    if dst.exists() and not force:
        actions.append(f"KEEP (already exists): {dst}")
        return
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)
    actions.append(f"COPIED: {src.name} -> {dst}")


def copy_tree(src: Path, dst: Path, force: bool, actions: list[str]) -> None:
    for item in sorted(src.rglob("*")):
        if not item.is_file() or "__pycache__" in item.parts or item.suffix == ".pyc":
            continue
        rel = item.relative_to(src)
        copy_file(item, dst / rel, force, actions)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, required=True,
                        help="Path to the cloned official challenge repository")
    parser.add_argument("--force", action="store_true",
                        help="Overwrite existing target files; use with care")
    args = parser.parse_args()

    repo = args.repo_root.expanduser().resolve()
    kit = Path(__file__).resolve().parents[1]
    required = [repo / "problem_statement.md", repo / "dataset" / "deletion_requests.csv"]
    missing = [p for p in required if not p.exists()]
    if missing:
        parser.error("repo-root does not look like the official challenge repository; missing: "
                     + ", ".join(str(p) for p in missing))

    actions: list[str] = []

    # Make reference docs available inside code/ so they can be included in code.zip.
    copy_tree(kit / "docs", repo / "code" / "docs" / "vanisight", args.force, actions)
    copy_tree(kit / "prompts", repo / "code" / "prompts" / "vanisight", args.force, actions)
    copy_tree(kit / ".agent" / "skills", repo / "code" / "docs" / "vanisight" / "agent_skills", args.force, actions)
    copy_file(kit / "AGENTS.md", repo / "code" / "docs" / "vanisight" / "agents_addendum.md", args.force, actions)
    copy_file(kit / "HACKATHON_COMPLIANCE.md", repo / "code" / "docs" / "vanisight" / "HACKATHON_COMPLIANCE.md", args.force, actions)

    # Exact required report locations. Templates must be completed with measured values.
    copy_file(kit / "templates" / "evaluation_report_template.md",
              repo / "code" / "evaluation" / "evaluation_report.md", args.force, actions)
    copy_file(kit / "templates" / "usage_report_template.md",
              repo / "code" / "evaluation" / "usage_report.md", args.force, actions)

    print(f"Vanisight workspace preparation finished for: {repo}")
    print("No prediction engine, output.csv, evaluation results, or log.txt was created.")
    print("Review the files below; complete report placeholders with actual measured results.")
    for item in actions:
        print(f"- {item}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
