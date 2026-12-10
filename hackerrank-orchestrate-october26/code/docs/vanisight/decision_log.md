# Architecture Decision Log

## D1 — Deterministic core, optional AI
**Decision:** The authoritative state, policy, plan, and output pipeline is deterministic. AI is limited to extraction/intent ambiguity.  
**Reason:** Exact schemas, evidence references, and action ordering are graded; a model-only answer is difficult to reproduce and validate.  
**Trade-off:** Requires careful parsers and explicit handling of ambiguity.

## D2 — Process corpus once
**Decision:** Build one normalized observation index and reuse it for all requests.  
**Reason:** Reduces repeated parsing/model costs and keeps evidence facts consistent.  
**Trade-off:** Requires a robust shared schema and provenance tracking.

## D3 — SQLite/dictionaries instead of graph infrastructure
**Decision:** Represent identity and data-flow graphs as indexed dictionaries/adjacency lists; use SQLite for snapshot inspection.  
**Reason:** The challenge scale does not justify operating a graph database in a ten-hour build.  
**Trade-off:** Custom graph traversal is less expressive than graph query language, but adequate for the required joins.

## D4 — No mandatory hosted model
**Decision:** Baseline must run with zero API calls.  
**Reason:** Keeps cost at $0, avoids quota failure, and supports reproducible grading.  
**Trade-off:** Ambiguous semantic tasks need better deterministic rules, optional local review, or an explicitly configured model.

## D5 — UI is optional and downstream
**Decision:** Build Streamlit only after the output engine passes regression/validation.  
**Reason:** The submission is primarily scored on output correctness and step sequences.  
**Trade-off:** UI scope is intentionally small and may not fit the baseline 10-hour schedule.

## D6 — Evidence-grounded, no destructive execution
**Decision:** Vanisight produces recommended remediation and verification steps; it does not execute actual deletion.  
**Reason:** The challenge asks for an audit and ordered plan, and destructive operations would be outside the safe scope of the supplied corpus task.  
**Trade-off:** Any real-world integration would need a separate, authorized and safety-reviewed execution design.
