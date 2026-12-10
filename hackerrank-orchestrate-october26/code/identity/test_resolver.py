import unittest
from pathlib import Path
import sys

REPO = Path(__file__).resolve().parent.parent.parent
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))
# Also remove standard 'code' from sys.modules if cached
sys.modules.pop("code", None)

import csv
from code.identity.resolver import IdentityResolver

DATASET = REPO / "dataset"

class TestIdentityResolver(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.resolver = IdentityResolver(
            DATASET / "user_identities.csv",
            DATASET / "user_audit_log.csv"
        )

    def test_sample_requests_resolution(self):
        with (DATASET / "sample_deletion_requests.csv").open("r", encoding="utf-8-sig") as f:
            for row in csv.DictReader(f):
                user = self.resolver.resolve_email(row["email"])
                self.assertIsNotNone(user, f"Failed to resolve sample email: {row['email']}")
                self.assertTrue(user.user_id.startswith("user_"))

    def test_eval_requests_resolution(self):
        with (DATASET / "deletion_requests.csv").open("r", encoding="utf-8-sig") as f:
            for row in csv.DictReader(f):
                user = self.resolver.resolve_email(row["email"])
                self.assertIsNotNone(user, f"Failed to resolve eval email: {row['email']}")
                self.assertTrue(user.user_id.startswith("user_"))

    def test_historical_email_resolution(self):
        # case_10: nadia.ionescu@yahoo.com changed to nadia.petrescu@yahoo.com
        user = self.resolver.resolve_email("nadia.ionescu@yahoo.com")
        self.assertIsNotNone(user)
        self.assertEqual(user.user_id, "user_10")
        self.assertIn("nadia.ionescu@yahoo.com", user.all_emails)

    def test_no_false_positive_on_decoy(self):
        # smartinez6461.jr@gmail.com is NOT smartinez6461@gmail.com
        user = self.resolver.resolve_email("smartinez6461.jr@gmail.com")
        self.assertIsNone(user)

if __name__ == "__main__":
    unittest.main()
