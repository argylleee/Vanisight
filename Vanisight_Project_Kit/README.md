# Vanisight — Temporal Evidence Fusion for Verified Data Deletion

**Tagline:** See what deletion leaves behind.

Vanisight is a proposed, evidence-grounded deletion-audit agent for the HackerRank Orchestrate October 2026 challenge, *Ghost Data Still Exists*. This package consolidates the architecture, build rules, security boundaries, implementation plan, evaluation approach, optional UI proposal, and AI-coding-agent skills discussed during planning. `HACKATHON_COMPLIANCE.md` maps every official deliverable to the guidance supplied and the work that still needs to be implemented.

> **Important:** This is a project specification and workflow kit, not a completed hackathon solution. It intentionally does not include the organizer dataset, predictions, a fabricated transcript, hidden answers, or claims of measured accuracy. Build and validate the solution in the official repository.

## How to use this kit

1. Clone the challenge repository from <https://github.com/interviewstreet/hackerrank-orchestrate-october26>.
2. Read the repository's official `AGENTS.md`, `README.md`, and `problem_statement.md` first. The repository's official instructions take precedence for challenge-specific behavior. Do **not** overwrite its root `AGENTS.md` or `log.txt` with this kit.
3. From anywhere, prepare the cloned repository with the helper below. It copies reference docs/prompts into `code/` and places report templates at the exact required paths, without overwriting existing files unless you pass `--force`.

   ```bash
   python /path/to/Vanisight_Project_Kit/starter_tools/prepare_workspace.py --repo-root /path/to/hackerrank-orchestrate-october26
   ```

   Replace both paths with your real paths. This helper does **not** implement the prediction engine, create `output.csv`, compute evaluation results, or create `log.txt`.
4. Implement the deterministic data/evidence pipeline first. Keep the UI optional until the output generator and evaluation work.
5. From the challenge repository root, run the structural validator: 

   ```bash
   python /path/to/Vanisight_Project_Kit/starter_tools/validate_output.py --dataset dataset --output output.csv
   ```

6. Complete `code/evaluation/evaluation_report.md` and `code/evaluation/usage_report.md` with real measured results and actual usage data. The templates must not be submitted with placeholders.

## Core proposal

Vanisight combines:

- one-time ingestion of CSV, JSON, SQLite-compatible SQL, log, text, PDF, and image evidence;
- current and historical identity resolution;
- time-aware reconstruction of each resource's state at `audit_at`;
- detection of active synchronization, import, replication, and restore paths that could recreate data;
- deterministic policy compilation from `deletion_rules.csv`;
- ordered, evidence-referenced findings, remediation, and verification steps;
- strict CSV/JSON validation and regression evaluation;
- an optional local Streamlit UI for exploring the real results.

## Suggested project layout inside the challenge repo

```text
<challenge-repo>/
├── AGENTS.md                         # Keep the official file; extend carefully if needed
├── README.md                         # Official challenge readme
├── problem_statement.md
├── dataset/                          # Input corpus; never include in submitted code.zip
├── output.csv                         # Required submission prediction file
├── log.txt                            # Coding-agent transcript per official AGENTS.md
└── code/
    ├── main.py
    ├── ingestion/
    ├── identity/
    ├── evidence/
    ├── policy/
    ├── output/
    ├── ui/                            # Optional, build only after core evaluation
    └── evaluation/
        ├── main.py
        ├── evaluation_report.md
        └── usage_report.md
```

See `docs/` for the contracts and detailed design, and `.agent/skills/` for reusable coding workflows.

## Technology principle

Default runtime/API spend: **$0**. Use Python standard library and SQLite first. Add free libraries only when required for PDFs, screenshots, or a UI. Do not make paid APIs or remote model availability a dependency for generating `output.csv`.

## Required submissions

The challenge README specifies three separate submission items: (1) the code archive built from the root `README.md` and `code/` as described in the official README, excluding `dataset/` and environment/build artifacts; (2) the generated root `output.csv` for all 518 requests; and (3) the official root `log.txt` transcript. This Vanisight Project Kit is **not** any of those three deliverables. Follow the current official repository instructions if they change. Review `HACKATHON_COMPLIANCE.md` before submitting.
