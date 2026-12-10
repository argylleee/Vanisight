# Risk Register and Mitigations

| Risk | Why it matters | Mitigation / test |
|---|---|---|
| False identity linkage | May accuse an unrelated customer's record of belonging to the subject | Exact alias graph, temporal audit history, no fuzzy match alone; synthetic lookalike-email test |
| Historical alias omitted | Leaves stale records undetected | Build aliases from current snapshot + audit log; search every exact alias |
| Post-audit evidence leakage | Changes a past-time answer using future information | Time-zone-aware cutoff applied to evidence and embedded observations; temporal leakage test |
| False success trusted | Workflow says complete while data remains | Compare direct resource snapshots, readbacks, and process configurations |
| Active flow missed | Data can be recreated after the audit | Model flows as resources with state; test enabled connector with currently empty destination |
| Backup misapplied | Could delete policy-retained data or fail to block restore | Implement `BACKUP_ARCHIVE` conditions separately from deletion; test blocked/unblocked restore cases |
| Tombstone over-deletion | Breaks required links to retained records | Keep permitted stable user ID; verify direct identifiers redacted |
| Shared support content deleted | Removes another customer's/agent's records | Apply conditional `SUPPORT_MESSAGE` redaction; distinguish subject-only attachments |
| Evidence parse failure hidden | Missing a file looks like clean absence | Store parse status and error; include manifest completeness check |
| LLM hallucinated resource/ID | Invalid steps can lower score and mislead users | Strict JSON schema, source-backed extraction, validate every resource/evidence ID |
| Wrong step sequence | Array order is part of scoring | Enum-based operation order, deterministic sorting, validator checks |
| API quota or availability | Batch run fails during final submission | Core system has no-model fallback and no required network calls |
| Token/cost report fabricated | Violates submission requirement | Capture provider usage from actual responses or report zero when no model used |
| UI steals build time | Nice interface but weak predictions | Defer UI until public regression and full-output validator pass |
| Secrets included in ZIP/log | Security and submission risk | Secret scan, `.env` exclusion, review log and archive contents |
