import unittest
from pathlib import Path
import sys

REPO = Path(__file__).resolve().parent.parent.parent
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))
sys.modules.pop("code", None)

from code.evidence.temporal import TemporalAnalyzer
from code.identity.resolver import IdentityRecord
from code.ingestion.parsers import Observation


def person(n: int) -> IdentityRecord:
    return IdentityRecord(f"user_{n}", "", f"p{n}@example.com", "", "", "")


def delete(t: str, account: str) -> dict:
    return {"source_system": "deletion_worker", "event_type": "DELETE_RECORD", "event_time": t, "resource_id": account}


class TestBatchElimination(unittest.TestCase):
    def test_pairs_only_what_elimination_decides(self):
        # Batch at 12:00: three deletes, three requests. user_1's evidence names account_a, which leaves user_2 and
        # user_3 sharing account_b and account_c: undecidable. A lone request at 18:00 gets the lone delete.
        linked = Observation("ev", "", "json", "2026-01-01T00:00:00Z", "2026-01-01T00:00:00Z", "account_service",
                             "account_a", "USER_PROFILE", subject_refs={"user_1"})
        acts = [delete("2026-09-01T11:00:00Z", r) for r in ("account_a", "account_b", "account_c")]
        acts.append(delete("2026-09-01T17:30:00Z", "account_d"))
        t = TemporalAnalyzer([linked], acts)
        got = t.assign_accounts([
            ("c1", person(1), "2026-09-01T12:00:00Z"), ("c2", person(2), "2026-09-01T12:00:00Z"),
            ("c3", person(3), "2026-09-01T12:00:00Z"), ("c4", person(4), "2026-09-01T18:00:00Z"),
        ])
        self.assertEqual(got, {"c4": "account_d"})

    def test_last_one_left_is_paired(self):
        linked = [Observation("ev", "", "json", "2026-01-01T00:00:00Z", "2026-01-01T00:00:00Z", "account_service",
                              f"account_{x}", "USER_PROFILE", subject_refs={f"user_{n}"}) for n, x in ((1, "a"), (2, "b"))]
        acts = [delete("2026-09-01T11:00:00Z", r) for r in ("account_a", "account_b", "account_c")]
        t = TemporalAnalyzer(linked, acts)
        got = t.assign_accounts([("c1", person(1), "2026-09-01T12:00:00Z"), ("c2", person(2), "2026-09-01T12:00:00Z"),
                                 ("c3", person(3), "2026-09-01T12:00:00Z")])
        self.assertEqual(got, {"c3": "account_c"})


if __name__ == "__main__":
    unittest.main()
