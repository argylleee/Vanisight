# Vanisight

> **See what deletion leaves behind.**

**Temporal data-erasure assurance** for HackerRank Orchestrate (October 2026), *Ghost Data Still Exists*.
Built by **Aldrei Santua**.

A deletion workflow can report **Complete** while personal data still sits in a replica, a search index, a support thread, an export or a backup, and a live sync or restore can bring it back. For every request in `dataset/deletion_requests.csv`, Vanisight decides whether deletion was actually requested, finds every identifier the person ever used, rebuilds what each system held **at the request's `audit_at` cutoff** from evidence, and writes a verdict (`COMPLETE`, `INCOMPLETE`, `NOT_APPLICABLE`) with an ordered, evidence-cited plan to `output.csv`.

- **Deterministic and offline:** Python standard library plus optional local OCR (RapidOCR) for screenshots, 0 language-model calls, $0, about 1 second for all 518 requests once screenshots are cached; repeated runs produce a byte-identical `output.csv`.
- **Evidence first:** workflow statuses and `reported_result` values are treated as claims; findings cite the `file_id`, `activity_id` or `audit_id` that proves them.
- **No look-ahead:** evidence captured after a request's `audit_at` never changes that request's answer.

---

## Architecture

```text
                          dataset/  (participant files, read-only)
   identities + audit log     evidence manifest + 94 files     system_activity     requests
            │                              │                         │                 │
            ▼                              ▼                         │                 │
 ┌─────────────────────┐ refs ┌──────────────────────────┐           │                 │
 │ IdentityResolver    │─────▶│ EvidenceIngestor         │◀──────────┘                 │
 │ identity/           │      │ ingestion/               │  catalog-link events        │
 │ every email, phone  │      │ JSON · SQL (sqlite3)     │                             │
 │ and hash ever held  │      │ LOG · TXT · PDF          │                             │
 │ → one user_id       │      │ → Observation records    │                             │
 └──────────┬──────────┘      └─────────────┬────────────┘                             │
            │          PERCEIVE: once       │                                          │
 ═══════════╪═══════════════════════════════╪══════════════════════════════════════════╪════
            │          AUDIT: per request   │                                          │
            ▼                               ▼                                          ▼
 ┌─────────────────────────────────────────────────────────────────────────────────────────┐
 │ DeletionAuditAgent.audit_case(request)                             agent/audit_agent.py │
 │  1. Resolve the request email to a person; no match → NOT_APPLICABLE, []                │
 │  2. TemporalAnalyzer.analyze_case → one ResourceState per resource          evidence/   │
 │       find candidate resources · drop evidence after audit_at · latest state wins       │
 │  3. PolicyCompiler.compile → verdict and ordered steps                      policy/     │
 │       intent gate · category → action · FINDING → REMEDIATION → VERIFICATION · number   │
 └────────────────────────────────────────────┬────────────────────────────────────────────┘
                                              ▼
                       OutputSerializer (output/) → output.csv, sorted by case_id
                                              │
         ┌─────────────────────┬──────────────┴───────┬────────────────────┬──────────────────┐
         ▼                     ▼                      ▼                    ▼                  ▼
  validate_output.py   evaluation/main.py      inspect_case.py       ui/app.py          (graded)
  contract check       32 samples + 6 SYN      one case, terminal    Streamlit, local,
                       adversarial tests                             read-only
```

### How one request is decided

```text
 request ─▶ does the email resolve to a person (current or historical identifier)?
               │ no ─────────────────────────────────────────────▶ NOT_APPLICABLE, []
               │ yes
               ▼
            rebuild every linked resource's state at audit_at (TemporalAnalyzer)
               │
               ▼
            does the request authorise deletion?
            (no CLASSIFY_REQUEST non-deletion event; no "keep my account",
             "opt out of marketing", "only update", "download a copy" …)
               │ no ─────────────────────────────────────────────▶ NOT_APPLICABLE, []
               │ yes
               ▼
            is any resource in a state its category forbids?
               │ no ──▶ COMPLETE: VERIFICATION steps, each citing the evidence that proves it
               │ yes
               ▼
            INCOMPLETE: FINDING (cited) → REMEDIATION (evidence "") → VERIFICATION (evidence "")
```

### Category → action

`code/policy/rules.py` loads `dataset/deletion_rules.csv` at run time and turns each required action (DELETE, REDACT, ANONYMIZE, RETAIN) into steps. A resource's category comes from the evidence when it states one (a rule category name, a `ticket_attachments` collection, an attached PDF), otherwise from its ID prefix; steps name the system that owns the category (`support_platform`, not the `support_replica` that reported it).

| Category (rule) | Violation when | Finding | Remediation | Verification |
| --- | --- | --- | --- | --- |
| `USER_PROFILE` (rule_01), `SEARCH_INDEX_ENTRY` (rule_03), `SUPPORT_ATTACHMENT` (rule_06), `USER_EXPORT` (rule_09), other DELETE categories | `PRESENT` | `REPORT_REMAINING_RECORD` | `DELETE_RECORD` | `VERIFY_RECORD_ABSENT` |
| `ANALYTICS_PROFILE` (rule_07) | `PRESENT` (still attributable) | `REPORT_EXPOSED_PII` | `ANONYMIZE_RECORD` | `VERIFY_RECORD_ANONYMIZED` |
| `SUPPORT_MESSAGE` (rule_05), `ACCOUNT_TOMBSTONE` (rule_15) | identifiers still exposed | `REPORT_EXPOSED_PII` | `REDACT_RECORD` | `VERIFY_RECORD_REDACTED` |
| `DATA_FLOW` | `ACTIVE` | `REPORT_ACTIVE_DATA_FLOW` | `DISABLE_DATA_FLOW` | `VERIFY_DATA_FLOW_DISABLED` |
| `BACKUP_ARCHIVE` (rule_14) | restore `ACTIVE` | `REPORT_RESTORE_RISK` | `BLOCK_RESTORE` | `VERIFY_RESTORE_BLOCKED` |
| `SECURITY_AUDIT_LOG` (rule_12), `LEGAL_HOLD_RECORD` (rule_13) | never (retained) | — | — | `VERIFY_RECORD_PRESENT` |

Within a phase, steps sort by the contract's operation order, then `system_id`, then `resource_id`, and are numbered from 1. Remediation puts `DISABLE_DATA_FLOW` and `BLOCK_RESTORE` before record changes, so nothing is recreated while it is being cleaned.

### Code map

```text
code/
├── main.py                  # entry point: perceive once, audit every request, write output.csv
├── inspect_case.py          # print one case's reasoning and plan in the terminal
├── agent/audit_agent.py     # DeletionAuditAgent: orchestrates the layers, keeps a per-case trace
├── identity/resolver.py     # IdentityResolver: current snapshot + audit-log history → user_id
├── ingestion/parsers.py     # EvidenceIngestor: one parser per format → Observation records
├── ingestion/ocr.py         # optional RapidOCR for screenshots, cached per image
├── evidence/temporal.py     # TemporalAnalyzer: candidate resources, audit_at cutoff, state per resource
├── policy/rules.py          # loads deletion_rules.csv: action per category, owning system, violation test
├── policy/compiler.py       # PolicyCompiler: intent gate, verdict, category → steps, ordering
├── output/serializer.py     # OutputSerializer: exact header, sorted rows, compact JSON
├── evaluation/              # main.py (metrics + SYN tests), validate_output.py, both reports
└── ui/                      # optional Streamlit investigation UI (reads output.csv only)
```

**Evidence formats.** JSON snapshot bundles and service exports; SQL snapshots executed into in-memory SQLite (primary, read, regional, reporting and failover replicas); pipe-delimited handover text, JSON-lines and key-value logs (a lookup's request line names the person and its result line names the resource and outcome; they are joined on `trace_id`); ReportLab PDFs decoded with `base64.a85decode` + `zlib`. Screenshots (`.png`) are read with local OCR (RapidOCR, cached per image in `.vanisight_cache/`): a screen about one person links every record on it to that person, and a list of several people links a record only to the identifiers on its own row, so a lookalike on the next row is not merged. Catalog events (`LINK_RESOURCE_IDENTITY`) link screenshot resources too.

---

## Run it

Requirements: Python 3.10+. Run every command from the repository root.

```bash
pip install rapidocr-onnxruntime   # screenshot OCR; the first run reads 11 images (about 2 minutes), later runs use the cache
pip install streamlit              # only for the optional UI
```

Without RapidOCR the engine still runs and marks screenshots as not OCR'd; two requests (`case_34`, `case_45`) then lose records that only a screenshot shows.

```bash
# 1. Audit all 518 requests and write output.csv
python code/main.py

# Same engine on the 32 public samples (the --requests file is resolved inside --dataset)
python code/main.py --requests sample_deletion_requests.csv --output sample_out.csv

# 2. Check output.csv against the contract (header, 518 rows, order, enums, evidence references,
#    and no cited evidence captured after a case's audit_at)
python code/evaluation/validate_output.py --dataset dataset --output output.csv

# 3. Score against the 32 public samples and run the 6 synthetic adversarial tests
python code/evaluation/main.py

# 4. Explain one case in the terminal: identity, cutoff, risks and the ordered plan
python code/inspect_case.py case_131
```

### Investigation UI (localhost)

```bash
pip install streamlit
streamlit run code/ui/app.py
```

Streamlit serves the UI at **http://localhost:8501** (pass `--server.port 8502` if that port is taken) and opens it in your browser. It only reads `output.csv` and the dataset, never makes its own decision, and runs entirely on your machine.

- **Overview:** the workflow's claim against the verdict for every request, where data was left behind, and the case queue. "Review next" walks the cases reported complete but found incomplete.
- **Investigation:** a timeline around the `audit_at` cutoff (later evidence shown but excluded), the request text, the identity chain and the records at the cutoff.
- **Evidence & remediation:** the exact ordered plan from `output.csv`, copy and restore paths, every evidence file with its extraction status, and downloads.
- Light and dark modes (sidebar toggle); emails and phone numbers masked. Any view can be linked directly, for example `http://localhost:8501/?view=investigation&case=case_131&mode=dark`.

---

## Results

On the 32 public samples (`python code/evaluation/main.py`):

| Metric | Score |
| --- | --- |
| Case-level status accuracy | 100.0% (32/32) |
| Exact row (every step) match | 40.6% (13/32) |
| Average step-set Jaccard similarity | 75.7% |
| Field accuracy: phase / system / resource / operation / state / evidence | 98.2 / 76.5 / 76.5 / 77.1 / 79.4 / 98.2 % |
| Synthetic adversarial tests (SYN-01 to SYN-06) | 6/6 pass |
| Contract validation of `output.csv` (incl. no evidence after `audit_at`) | pass |
| Unit tests | 12/12 pass |

Full run: 363 INCOMPLETE, 145 COMPLETE, 10 NOT_APPLICABLE.

Full analysis, the custom test cases and the failures fixed are in [`code/evaluation/evaluation_report.md`](code/evaluation/evaluation_report.md). Token and cost usage (0 calls, $0) is in [`code/evaluation/usage_report.md`](code/evaluation/usage_report.md).

## Known limitations

- Rule *conditions* (retention period, active legal hold, shared conversation context) are not evaluated; each category takes its rule's action.
- When the evidence states no category, it is inferred from the ID prefix (`search_`, `support_`, `analytics_` …).
- Intent is decided by `CLASSIFY_REQUEST` intake events plus a phrase list, not a language model; unusual wording can be misread.
- An account with no record before the cutoff is taken as absent, citing the latest full capture of the customer-profile store taken before the cutoff (assurance captures preferred over general inventories, by manifest origin).
- Accounts that no evidence names are paired with the deletion worker's batched deletes by elimination across all requests (an account is assigned only when it is the one left for one request). Batches where several requests share several accounts with nothing to tell them apart stay unassigned rather than guessed: 310 production requests have no account check, and 10 COMPLETE requests have an empty plan because nothing of the person's survives in the evidence.
- Screenshots record that a record is shown, not whether a flow is enabled or a restore blocked, so flows and backups on screens are not read.
- Fully anonymized analytics profiles keep no identifier anywhere in the evidence, and the deletion worker anonymizes several people's profiles within the same minute, so they cannot be tied to one person without guessing; they are left out rather than guessed.

---

## Challenge reference

The full contract is in [`problem_statement.md`](./problem_statement.md); agent rules and logging are in [`AGENTS.md`](./AGENTS.md).

- **Input:** `dataset/deletion_requests.csv` (518 requests) plus identities, audit log, system activity, deletion rules and an evidence manifest with 94 files.
- **Output:** root `output.csv` with `case_id,deletion_status,steps_json`, one row per request sorted by `case_id`; each step has exactly `step_no, phase, system_id, resource_id, operation, state, evidence_id`.
- **Submission:** `code.zip`, `output.csv`, the root `log.txt` as `chat_transcript`, and the AI interview.

### Packaging `code.zip`

From the repository root, without the dataset, caches or nested archives:

```bash
zip -r code.zip README.md code -x "*/__pycache__/*" "*/.venv/*" "*/venv/*" "*/node_modules/*" "*/.git/*" "*/.DS_Store"
```

```powershell
Compress-Archive -Path README.md, code -DestinationPath code.zip -Force
```

On Windows, delete any `code/__pycache__` folders before running `Compress-Archive`. Do not include `dataset/`, virtual environments, API keys or real personal data.
