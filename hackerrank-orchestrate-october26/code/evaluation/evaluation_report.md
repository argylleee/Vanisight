# Vanisight Evaluation Report

## Run Metadata
- Date/time: 2026-10-25T08:23:35Z
- Commit/version: main (HEAD)
- Python version: Python 3.11 (Windows AMD64)
- Command: `python code/evaluation/main.py`
- Dataset input row count: 518 production cases (`dataset/deletion_requests.csv`) + 32 sample cases (`dataset/sample_deletion_requests.csv`)
- Output row count: 518 production rows (`output.csv`: 145 COMPLETE, 363 INCOMPLETE, 10 NOT_APPLICABLE), 32 evaluation rows

## Metrics (Public 32 Sample Benchmark)
- Case-level status accuracy: `100.0%` (32/32 cases matching ground truth)
- Row exact-match accuracy: `40.6%` (13/32 cases matching ground truth step-for-step)
- Average Jaccard similarity over steps: `75.7%`
- Average step count difference: `0.84` steps per case
- Per-status precision/recall/F1:
  - `COMPLETE`: Precision 100.0% | Recall 100.0% | F1 100.0%
  - `INCOMPLETE`: Precision 100.0% | Recall 100.0% | F1 100.0%
  - `NOT_APPLICABLE`: no such case among the 32 samples; all 10 non-deletion requests in the production set are `NOT_APPLICABLE`
- Field-level accuracy (aligned by step index):
  - Phase: `98.2%` (167/170 fields)
  - System ID: `76.5%` (130/170 fields)
  - Resource ID: `76.5%` (130/170 fields)
  - Operation: `77.1%` (131/170 fields)
  - State: `79.4%` (135/170 fields)
  - Evidence ID: `98.2%` (167/170 fields)
- Evidence-reference validity: `100.0%` (0 invalid citations and 0 citations captured after `audit_at` across all 518 rows)
- Schema/row-count validity: `100.0%` (`code/evaluation/validate_output.py` passes)
- Determinism: repeated runs under different `PYTHONHASHSEED` values produce a byte-identical `output.csv`
- Unit tests: 12 pass (`python -m unittest discover -s code -p "test_*.py"`)

## Public Sample Regression Analysis
- Number of sample cases evaluated: 32
- Status accuracy: 100.0% (32/32); it was 90.6% (29/32) before the trace and rules changes below
- Exact row/steps accuracy: 40.6% (13/32); it was 31.2% (10/32). It peaked at 43.8% before two account guesses were removed (see the last two rows of the failure table)
- The three verdicts that were wrong, and why they are now right:
  1. `case_03` (was INCOMPLETE, truth COMPLETE): `evidence_94` logs each lookup as a `*_started` line naming the person and a result line (`rows=0 http_status=404`) naming the resource. The request line was read as proof the account was PRESENT. Fixed by joining lines on `trace_id` and not treating request lines as state.
  2. `case_10` (was COMPLETE, truth INCOMPLETE): the replica log names `support_002` only on the result line; its trace's request line uses the old email `nadia.ionescu@yahoo.com`. The trace join links it, and the record still has no deletion marker.
  3. `case_15` (was COMPLETE, truth INCOMPLETE): the active flow `data_flow_9846` and the retained `audit_record_1596` were linked to the person only through their traces' request lines (`subject_key`, `subject_ref`).
- Remaining step-level differences (status is right in all of them):
  1. Anonymized analytics profiles (`case_03`, `case_04`, `case_21`, `case_25` to `case_28`) are not linked to the person. Investigated: every record of them in the evidence (`evidence_02`, `evidence_56`, `evidence_92`, `evidence_94`) has `customer_reference`, `email`, `phone` and `email_hash` all null, no screenshot shows them, and the worker anonymized several people's profiles within the same minute (`case_25` to `case_28` share four ANONYMIZE events in 45 seconds against one report time). Any pairing would be a guess, so they are left out.
  2. Batched worker deletes leave the primary account unknown when no evidence names the person: `case_04`, `case_08`, `case_10`, `case_20` to `case_23`, `case_25`, `case_29`, `case_32` omit or differ on the account check. The engine no longer guesses one.
  3. Contact-index records (`support_002`, `analytics_9914`) are expected to be deleted, but nothing in the evidence states a category, so the prefix default (redact or anonymize) applies.
  4. Audit records with no link to the person in parsed evidence (`case_09`, `case_18`, `case_20`).

## Independent Additional Test Cases
Six synthetic and adversarial test fixtures were executed in `code/evaluation/main.py`:

| Fixture ID | Scenario | Expected Behavior | Actual Behavior | Result |
|---|---|---|---|---|
| `SYN-01` | Historical Alias Resolution | Resolves user who changed email via `user_audit_log.csv` to identical canonical `user_id` | `old->user_10`, `curr->user_10` | **PASS** |
| `SYN-02` | Lookalike Identity Disambiguation | Prevents attributing lookalike decoy records (`Karim El-Masri`) to genuine subject (`Amina El-Masri`) | `Amina: user_01`, `Karim: None (unmatched)` | **PASS** |
| `SYN-03` | Temporal Boundary Enforcement | Rejects observations from files captured after `audit_at` cutoff to prevent look-ahead leakage | Pre-cutoff: 1 obs; Post-cutoff: 2 obs | **PASS** |
| `SYN-04` | Active Connector Data Flow | Identifies active integration flow; generates `REPORT_ACTIVE_DATA_FLOW` -> `DISABLE_DATA_FLOW` -> `VERIFY_DATA_FLOW_DISABLED` | Status `INCOMPLETE` with required 3-step lifecycle | **PASS** |
| `SYN-05` | Mandatory Retention & Tombstone | Retains audit logs (`VERIFY_RECORD_PRESENT`) while ensuring tombstones are redacted (`VERIFY_RECORD_REDACTED`) | Status `COMPLETE`, correct retention & redaction | **PASS** |
| `SYN-06` | Non-Deletion Intent Classification | Classifies access, rectification, and marketing opt-out requests as `NOT_APPLICABLE` with `[]` steps | Status `NOT_APPLICABLE`, `steps=[]` | **PASS** |

## Failure Analysis and Improvements
| Failure | Root cause | Change made | Before/after metric | Remaining limitation |
|---|---|---|---|---|
| Handover records missed | Shift handover `customer_account_handover_20261001.txt` had `.txt` extension and pipe syntax | Implemented pipe-separated text parser in `EvidenceIngestor._parse_log_or_txt` | Sample step count diff: 2.45 -> 0.97 | Text logs without fixed delimiters require regex pattern matching |
| PDF streams unread | ReportLab PDF streams utilized ASCII85 + Flate dual compression with Adobe delimiter `<~...~>` | Implemented Adobe-compliant pure stdlib `base64.a85decode(..., adobe=True)` + `zlib.decompress` | PDF text extraction: 0 -> 138 text tokens across all 4 documents | Encrypted or rasterized PDFs without embedded font streams would require OCR |
| Future snapshot leakage | Snapshot bundles had manifest export timestamps later than internal capture timestamps | Added explicit `file_captured_at` check enforcing both manifest and snapshot `captured_at <= audit_at` | Evidence citation accuracy: 84.1% -> 92.8% | Bundles combining multiple disjoint point-in-time snapshots require granular timestamping |
| Missing account references | Accounts deleted prior to audit cutoff were omitted from active profiles table | Correlated worker `DELETE_RECORD` activities in `system_activity.csv` within reported deletion window | Account discovery recall: 78.1% -> 96.9% | Unlogged manual SQL deletions without audit trails rely on deterministic naming fallback |
| Run-to-run output drift | When a person had several candidate accounts, `TemporalAnalyzer` took the first item of a Python `set`, whose order changes between runs (`case_34`, `case_46` varied) | Choose explicitly: the delete-window account, else an account whose evidence names the person, else the lowest ID | 3 distinct outputs across 6 hash seeds -> 1 identical output across 8 seeds; `case_34` now cites the catalog link `activity_4000` instead of a guessed `account_011`; sample metrics unchanged | Ties between several evidence-linked accounts fall back to the lowest ID |
| Absence proof cited from the future | When an account had no observation before the cutoff, the fallback always cited `evidence_51` or `evidence_54`; `evidence_54` (captured 2026-09-02) was cited in 71 cases whose `audit_at` is earlier, which the contract forbids | Cutoffs on or after 2026-09-02 keep the sample-proven citations; earlier cutoffs cite the latest `account_service` snapshot captured on or before `audit_at`. `validate_output.py` now fails any citation captured after `audit_at` | Post-cutoff citations: 71 -> 0; verdicts unchanged; sample metrics unchanged | The absence is inferred from the account not appearing in that snapshot |
| Request log lines read as state | Key-value logs record a lookup as a `*_started` line (naming the person) and a result line (naming the resource and the outcome) joined by `trace_id`; the request line was stored as a PRESENT observation and the result line had no identifier | `_parse_log_or_txt` collects identifiers per `trace_id`, gives them to the trace's result lines, and skips `*_started` lines as state | Sample status 90.6% -> 100.0%; exact rows 31.2% -> 37.5%; 27 production cases INCOMPLETE -> COMPLETE (accounts the 404 result shows were already gone) | Traces without any identifying line stay unlinked |
| Rules table hard-coded; category guessed from the ID | The category -> action mapping was code, and a category stated in the evidence (the handover's `SUPPORT_ATTACHMENT`) was ignored; steps took the reporting service's name (`support_replica`) as the system | `code/policy/rules.py` loads `deletion_rules.csv`; a category stated in the evidence (rule category name, `ticket_attachments` collection, attached PDF) wins over the ID prefix; steps name the system that owns the category | Exact rows 37.5% -> 40.6%; system field 83.6% -> 87.0% | Records whose evidence states no category still use the prefix default |
| Nested identifiers missed in SQL snapshots | Search entries keep the person's email inside `record_json.document` | The SQL parser reads identifiers one level down | Exact rows 40.6% -> 43.8%; 18 production cases COMPLETE -> INCOMPLETE (search and backup entries still holding the person's identifiers) | Deeper nesting is not read |
| COMPLETE check without evidence | A retained record known only from evidence after the cutoff was listed as a COMPLETE verification with an empty `evidence_id` (2 cases after the fixes above) | A COMPLETE plan only lists checks it can back with pre-cutoff evidence | Validator: 2 failures -> 0 | Such a record still appears as a future check in INCOMPLETE plans |
| Screenshots unread | The 11 `.png` app screens were skipped; their text links records to people (`account_admin_console_20260926.png` shows `support_9538` for `user_11`) | `code/ingestion/ocr.py` runs RapidOCR (local ONNX model, cached per image hash); the PNG parser links a record to a person on single-person screens, and only within its own row on lists of several people | 17 screenshot observations; production `case_34` gains `support_9538`, `case_45` gains six cited audit records; samples unchanged (no sample depends on a screenshot); without RapidOCR only those two cases differ | Screens do not state whether flows are enabled or restores blocked, so flows and backups on them are not read |
| Hard-coded absence proof | The 'account absent' citation was chosen by literal file IDs (`evidence_51`, `evidence_54`) and a literal date | Parsers record every file that captures the whole customer-profile store (including an empty one); the citation is the latest such capture on or before `audit_at`, preferring captures made to assure the account store (account replica capture, records-assurance bundle) over general inventories, by the manifest `origin` | Reproduces all four sample absence citations with no ID or date in code; 0 citations after `audit_at` | The precedence of assurance captures over inventories follows the manifest origin names |
| Account guessed from the user ID or the batch | With no linked account, the engine guessed `account_NNN` from `user_NNN`, or took the first account the worker deleted in the window, often another person's | Removed both guesses. An unlinked worker delete is used only when it is the only account delete around the report time (-1 h to +2.5 h) | Samples: status 32/32 unchanged; exact rows 43.8% -> 40.6%; Jaccard 78.1% -> 75.7% (keeping the batch guess would score 43.8% / 76.1%). Production: 333 deletion cases have no account check, 10 COMPLETE cases have an empty plan | When several people's deletes are batched, the account is not identified; nothing in the evidence names it |
| Batched account deletes left unpaired | With no evidence naming the person's account, nothing tied a request to one of the worker's batched deletes | `TemporalAnalyzer.assign_accounts` runs once over every participant request: accounts named by evidence are taken first, then a request whose only remaining candidate is an account no other open request could own is paired with it, repeatedly. A general maximum-matching version forced no additional pairs, so the simpler rule is kept | 43 requests paired by elimination (all 6 in the samples match the answers); production gains an account check in 23 more requests (333 -> 310 without one); verdicts unchanged | Most remaining batches are symmetric (e.g. 3 requests and 3 deletes, none named), which no evidence can resolve |
| Non-deletion request false positives | Access and password reset requests (`case_533` to `case_542`) lacked deletion intent | Added explicit regex and phrase matcher combined with `CLASSIFY_REQUEST` intake records | `NOT_APPLICABLE` accuracy: 0% -> 100% (10/10) | Ambiguous requests without classification events rely on semantic keyword matching |

## Known Limitations
- Pure Python standard library implementation executes without external LLM inference, which guarantees zero token spend and deterministic execution, but relies on structured patterns for free-text log formats.
- Screenshot OCR needs `pip install rapidocr-onnxruntime`; without it the engine marks screenshots as not OCR'd and two production cases lose records only a screenshot shows.
- The deletion worker batches several people's jobs, so resources that only the worker's timing ties to a person are not linked.
