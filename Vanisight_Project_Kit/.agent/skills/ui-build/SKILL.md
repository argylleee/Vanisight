---
name: ui-build
description: Use when implementing the optional read-only Vanisight Streamlit UI, only after the batch engine and evaluation are stable.
---

# Skill: Optional Vanisight UI

## Use when
Implementing the optional Streamlit interface after the batch engine and evaluation are stable.

## Steps
1. Read `docs/ui_proposal.md` for product identity, visual direction, navigation, and view specs.
2. Load generated result artifacts; do not build a second decision engine.
3. Start with Overview KPIs computed from the actual run and a searchable case list.
4. Build case detail with identity links, source evidence, timestamp timeline, resource records, and clear audit cutoff.
5. Display remediation steps in their required order; differentiate observed evidence from proposed actions.
6. Add an evidence-grounded lineage graph only if the underlying edges are supported by source observations.
7. Provide download of the validated root output file.
8. Keep the UI local, read-only, low-dependency, and free of external network calls by default.
9. Make extraction failure and conflicting evidence visible.
10. Confirm that the UI does not change `python code/main.py` behavior or submission packaging.

## Do not
- build the UI before the output engine has a passing regression run;
- invent KPIs, graph edges, or confidence values not emitted by the engine;
- show post-cutoff facts as if they informed the selected audit;
- present planned remediation as completed;
- expose unnecessary raw PII in overview pages;
- claim authentication or production deployment safety that is not implemented.

## Done when
Users can browse real cases, trace conclusions to evidence, inspect the timeline and plan, and download the validated CSV without changing any audit decisions.
