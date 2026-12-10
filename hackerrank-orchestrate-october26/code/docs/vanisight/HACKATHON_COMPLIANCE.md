# HackerRank Challenge Compliance Matrix

**Purpose:** This matrix distinguishes what this planning kit supplies from what the actual challenge submission must still implement and produce.

**Important:** `Vanisight_Project_Kit.zip` is a developer blueprint. It is **not** the required `code.zip`, and it is not a finished prediction submission. Do not upload this kit as the code submission without first building and evaluating the solution in the official repository.

## Requirement-by-requirement status

| Official requirement | Guidance supplied by this kit | What must still happen in the challenge repository |
|---|---|---|
| Read all input CSV files | Architecture, data-contract and ingestion skills specify required inputs | Implement and run parsers for every relevant CSV; verify headers, rows and joins |
| Read local media and evidence files | Ingestion guidance covers SQL, JSON, logs, text, PDF and images; inventory helper checks manifest path availability | Implement extraction for every supplied media type, log parser/extraction outcomes, investigate failures, and feed extracted facts into the engine |
| Produce root `output.csv` with exact schema | Contract, policy planner guidance and structural validator | Implement `code/main.py`; run it to create the actual root-level file with one result for every input request |
| Exact 518 data rows sorted by `case_id` | Rules and validator check count and lexical sorting | Run against the current challenge dataset and repair any errors |
| Correct statuses and steps | Architecture, policy rules and planning skills define decision logic | Implement identity resolution, audit-time state reconstruction, rules, finding/remediation/verification generation, and evidence references; correctness is not proven by a schema check alone |
| No hardcoded test labels or file-specific answers | Multiple instructions prohibit organizer truth and case-ID-specific prediction branches | Keep prediction logic data-driven; use sample outputs only for testing and evaluation |
| Include evaluation workflow | Evaluation strategy and report template | Implement or complete `code/evaluation/main.py`, run sample regression plus at least three independent custom cases, calculate real metrics, document failures and fixes |
| Include evaluation report at required path | Template is provided; workspace helper places it at `code/evaluation/evaluation_report.md` | Replace every placeholder with actual results and the real test cases |
| Include usage report at required path | Usage template and zero-model-call guidance are provided | Record actual final full-dataset run, exact model providers/names if used, call/token counts and estimated costs; report zeros only if no model was used |
| Provide `code.zip` | Packaging checklist and instructions are provided | Package the runnable `code/` directory and root `README.md` as specified; exclude `dataset/`, environments, caches, build outputs and nested archives |
| Provide `output.csv` separately | Contract and validator supplied | Upload the generated root-level file, not the blank `dataset/output.csv` template |
| Provide the official chat transcript | Instructions preserve the need for the official root `AGENTS.md` | Launch the compatible coding agent from the challenge repo root; maintain the official `log.txt` according to official instructions and upload it separately. Do not fabricate it |
| UI | Optional design proposal | UI is not required for core scoring. If built, keep it read-only, evidence-grounded, and separate from prediction logic |
| AI Judge interview | Preparation document supplied | Be ready to explain actual architecture, tradeoffs, measured results and limitations; never claim unimplemented features |

## Official output contract summary

- Required CSV header, exactly: `case_id,deletion_status,steps_json`
- One row for every input row; current repository guidance specifies 518 rows.
- `deletion_status` must be `COMPLETE`, `INCOMPLETE`, or `NOT_APPLICABLE`.
- `steps_json` is a valid JSON array. Each step has `step_no`, `phase`, `system_id`, `resource_id`, `operation`, `state`, `evidence_id`.
- Step numbers start at 1 and increase consecutively.
- `NOT_APPLICABLE` uses `[]`.
- `COMPLETE` contains only current-state verification steps backed by evidence.
- `INCOMPLETE` contains supported findings, the full policy-based proposed remediation plan, and proposed future verification checks.
- Finding evidence IDs must refer to `file_id`, `activity_id`, or `audit_id` values supplied by the corpus. Proposed remediation and future verification steps for incomplete cases use an empty `evidence_id`.
- Order phases as FINDING, REMEDIATION, VERIFICATION. Within each phase, follow operation order in the official problem statement, then sort by `system_id` and `resource_id` ascending.
- The workflow's reported status and operation results are claims, not proof. Respect `audit_at`; do not use later evidence to decide an earlier audit.

## Recommended final verification commands

Run these from the **root of the official challenge repository** (after building the solution):

```bash
python code/main.py
python /path/to/Vanisight_Project_Kit/starter_tools/validate_output.py --dataset dataset --output output.csv
python code/evaluation/main.py
```

Replace `/path/to/Vanisight_Project_Kit` with the actual location of the extracted kit. The validator checks structure and references; the evaluation program must measure semantic accuracy against the public sample and independent test fixtures. Both checks are required for confidence.

## Code ZIP packaging

The challenge README gives commands that include the root `README.md` and `code/`. For example, from the official repository root on macOS/Linux:

```bash
zip -r code.zip README.md code -x "*/__pycache__/*" "*/.venv/*" "*/venv/*" "*/node_modules/*" "*/.git/*" "*/.DS_Store" "*.zip" "*.tar" "*.gz" "*.tgz" "*.7z" "*.rar"
```

Inspect the archive contents before upload. Do not include `dataset/`, `output.csv`, `log.txt`, local credentials, caches, virtual environments, or nested archives in `code.zip`; the official output and transcript are separate submission items.
