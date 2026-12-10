---
name: identity-temporal-analysis
description: Use when building Vanisight identity linking, historical alias search, per-resource state reconstruction, primary vs replica comparison, or audit_at cutoff handling.
---

# Skill: Identity Resolution and Temporal Evidence Fusion

## Use when
Building identity linking, historical alias search, state reconstruction, replica comparisons, or cutoff handling.

## Steps
1. Normalize request emails consistently and resolve them to a stable user ID using current identities.
2. Apply audit-log changes chronologically to build current and historical identifier sets; retain effective times and evidence refs.
3. Index the supported identifiers: stable user ID, email, old email, phone, email hash, explicit resource references.
4. Search exact aliases first across all normalized observations, including direct DB snapshots and indirect systems.
5. For each case, enforce `audit_at` on capture/observation facts using the timestamps meaningful to the source.
6. Group by `(system_id, resource_id)` and distinguish stored record state, workflow operation claims, and active process configuration.
7. Investigate discrepancies among primary, read, regional, reporting, and failover replicas.
8. Discover active data flows/restore paths using explicit evidence and stable resource references.
9. Carry evidence IDs and conflicting observations through the result; unknown is not absent.
10. Test a historical alias, a lookalike email, and post-cutoff evidence.

## Do not
- merge users on name similarity alone;
- rely on the request email only;
- use global latest timestamp without per-resource/system scope;
- include evidence after `audit_at` in the decision;
- infer active data flows based solely on a record match.

## Done when
Per-case findings can be traced to source facts, alias mapping is explainable, future evidence is excluded, and uncertainty/contradictions remain visible.
