import csv
import json
from pathlib import Path
from typing import Any, Dict, List, Tuple


HEADER = ["case_id", "deletion_status", "steps_json"]


class OutputSerializer:
    """Serializes engine results into root-level output.csv conforming to the contract."""

    @staticmethod
    def serialize_and_save(
        results: List[Tuple[str, str, List[Dict[str, Any]]]],
        output_path: Path
    ) -> int:
        # Sort rows strictly by case_id as string
        sorted_results = sorted(results, key=lambda r: str(r[0]))

        with output_path.open("w", encoding="utf-8", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(HEADER)
            for cid, status, steps in sorted_results:
                steps_str = json.dumps(steps, separators=(",", ":"))
                writer.writerow([cid, status, steps_str])

        return len(sorted_results)
