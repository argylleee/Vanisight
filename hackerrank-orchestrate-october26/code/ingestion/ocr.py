"""Optional OCR for screenshot evidence (RapidOCR, `pip install rapidocr-onnxruntime`).

Results are cached per image hash under <repo>/.vanisight_cache/ocr, so a run after the first takes no OCR time
and reads the same text every time. Without the package and without a cached result, read_rows returns None
and the caller records the screenshot as not OCR'd.
"""
import hashlib
import json
from pathlib import Path
from typing import List, Optional, Tuple

CACHE_DIR = Path(__file__).resolve().parent.parent.parent / ".vanisight_cache" / "ocr"
ROW_TOLERANCE = 10  # px: OCR boxes whose vertical centres are this close form one table row

_engine = None


def _ocr_lines(path: Path) -> Optional[List[Tuple[float, float, str]]]:
    """(vertical centre, left edge, text) for every text box, or None when no OCR engine is installed."""
    global _engine
    if _engine is None:
        try:
            from rapidocr_onnxruntime import RapidOCR
        except ImportError:
            return None
        _engine = RapidOCR()
    result, _ = _engine(str(path))
    return [
        (sum(p[1] for p in box) / 4, min(p[0] for p in box), text)
        for box, text, _score in (result or [])
    ]


def read_rows(path: Path) -> Optional[List[str]]:
    """The screenshot's text as rows, top to bottom, each row's boxes joined left to right."""
    digest = hashlib.sha256(Path(path).read_bytes()).hexdigest()
    cached = CACHE_DIR / f"{digest}.json"
    if cached.exists():
        lines = [tuple(x) for x in json.loads(cached.read_text(encoding="utf-8"))]
    else:
        lines = _ocr_lines(Path(path))
        if lines is None:
            return None
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        cached.write_text(json.dumps(lines), encoding="utf-8")

    rows: List[List[Tuple[float, float, str]]] = []
    for line in sorted(lines):
        if rows and line[0] - rows[-1][-1][0] <= ROW_TOLERANCE:
            rows[-1].append(line)
        else:
            rows.append([line])
    return [" | ".join(t for _, _, t in sorted(row, key=lambda l: l[1])) for row in rows]
