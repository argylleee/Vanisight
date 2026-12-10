# Free Tooling and Dependency Strategy

## Baseline: zero paid API dependency

The solution must run without a hosted model. Keep the first working implementation free and local.

| Need | Recommended tool | Reason | Install/cost note |
|---|---|---|---|
| CSV and JSON | Python standard library (`csv`, `json`) | Exact schemas and deterministic output | Included with Python; $0 |
| Timestamps and path handling | `datetime`, `zoneinfo`, `pathlib`, `re` | Time-aware evidence and parsing | Included with Python; $0 |
| SQL evidence | `sqlite3` | Execute/inspect SQLite-compatible snapshots in memory | Included with Python; $0 |
| Unit tests | `unittest` | Regression and contract tests | Included with Python; $0 |
| PDF text extraction | `pypdf` or PyMuPDF | Read text from PDFs | Free/open source; install package |
| Screenshot OCR | Tesseract OCR plus optional `pytesseract` and Pillow | Local text extraction from PNGs | Free; Tesseract executable must also be installed |
| Optional UI | Streamlit | Python-native local dashboard | Free/open source; optional dependency |
| Optional charts | Streamlit-native charts or Graphviz if installed | Simple graphs and timelines | Prefer built-ins to reduce setup |
| Optional AI classification | A verified, available free tier or no model | Ambiguous multilingual intent only | Free tiers have quotas/terms; baseline must still work without it |
| Development assistance | Existing coding assistant / free-tier code completion | Generate and debug code faster | Quotas and features vary by provider |

## Minimal `requirements.txt` suggestion

Keep dependencies aligned to code actually used. A possible starting file is:

```text
pypdf
Pillow
pytesseract
streamlit
```

These packages are optional by module. If Tesseract OCR is used, install its system executable separately and document the setup. Do not install UI or OCR libraries if that module is not in use. Prefer pinning versions once the environment has been tested.

## Avoid at first

- paid LLM APIs as a required path;
- a vector database or embeddings for exact identifier lookup;
- a graph database server;
- Kubernetes, cloud deployments, or elaborate orchestration frameworks;
- a separate JavaScript frontend;
- large local language models with expensive downloads or slow inference.

## Optional free model use

Only introduce a model if evaluation proves a real need, such as ambiguous multilingual request intent or visual interpretation of a screenshot. Verify current free-tier availability, limits, terms, and retention policy when implementing because they can change. Keep model responses structured and validate them in code. Record actual input/output token usage and actual provider/model names in `usage_report.md`.
