# Vanisight Model Usage and Cost Report

## Full-Dataset Run
- Date/time: 2026-10-25T07:56:38Z
- Input request count: 518 deletion requests (`dataset/deletion_requests.csv`)
- Command: `python code/main.py`
- Did the run use a hosted/local language model? `No`. A local OCR model (RapidOCR, ONNX) reads the 11 screenshots; it is not a language model, makes no network calls and has no token cost.

## Per-Model Usage
| Provider | Exact model name | Calls | Input tokens | Output tokens | Total tokens | Cost basis/date | Estimated cost |
|---|---|---:|---:|---:|---:|---|---:|
| None | None (Pure Python stdlib) | 0 | 0 | 0 | 0 | Deterministic / N/A | $0.00 |
| Local (RapidOCR, `rapidocr-onnxruntime` 1.4.4) | PP-OCR detection + recognition (ONNX) | 11 images, first run only; cached afterwards | n/a (OCR, not tokenized) | n/a | n/a | runs on the local CPU | $0.00 |

## Overall Usage
- Model calls: 0
- Input tokens: 0
- Output tokens: 0
- Total tokens: 0
- Average total tokens per request: 0.0
- Total estimated model cost: $0.00
- Estimated model cost per request: $0.00

## Calculation and Source
Vanisight is implemented entirely as a deterministic, pure Python standard library rule and temporal inference engine (`code/identity/resolver.py`, `code/ingestion/parsers.py`, `code/evidence/temporal.py`, `code/policy/compiler.py`, and `code/output/serializer.py`).

No commercial, hosted, or local language models (LLMs) were invoked during the execution of `code/main.py` or `code/evaluation/main.py`. Token counts and model API expenditures are precisely zero ($0.00).

All multi-format evidence ingestion (SQLite memory parsing, ReportLab PDF stream decoding, JSON line parsing, system activity log correlation) is executed using native Python standard library modules (`sqlite3`, `zlib`, `base64`, `json`, `csv`, `re`).

## Privacy and Limits
Because zero data was sent to any external model provider or cloud API:
1. No customer PII, email addresses, phone numbers, or hashes left the local environment.
2. No terms of service or data retention agreements were breached.
3. Execution is 100% offline, reproducible, and compliant with enterprise privacy and data sovereignity requirements.
