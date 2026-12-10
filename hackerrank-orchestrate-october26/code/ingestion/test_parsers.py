import unittest
from pathlib import Path
import sys

REPO = Path(__file__).resolve().parent.parent.parent
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))
sys.modules.pop("code", None)

from code.identity.resolver import IdentityResolver
from code.ingestion.parsers import EvidenceIngestor

DATASET = REPO / "dataset"

class TestEvidenceIngestion(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.resolver = IdentityResolver(
            DATASET / "user_identities.csv",
            DATASET / "user_audit_log.csv"
        )
        cls.ingestor = EvidenceIngestor(DATASET, cls.resolver)

    def test_all_manifest_files_have_diagnostics(self):
        # Must have diagnostics for 94 files
        self.assertEqual(len(self.ingestor.diagnostics), 94)
        failures = [fid for fid, d in self.ingestor.diagnostics.items() if d.get("status") == "failed"]
        self.assertEqual(failures, [], f"Files failed parsing: {failures}")

    def test_observations_extracted(self):
        self.assertGreater(len(self.ingestor.observations), 1000)
        # Check that we have observations across all major systems
        systems = {obs.system_id for obs in self.ingestor.observations}
        self.assertTrue({"account_service", "analytics_platform", "search_service", "support_platform"}.issubset(systems))

    def test_log_result_line_inherits_trace_identity(self):
        # The 404 result line names only the resource; its trace's "started" line names the person.
        obs = [o for o in self.ingestor.observations if o.resource_id == "account_7566" and o.evidence_id == "evidence_94"]
        self.assertTrue(obs)
        self.assertTrue(all(o.observed_state == "ABSENT" for o in obs), "a *_started request line is not a state")
        self.assertTrue(any("l.fontaine46@yahoo.com" in o.subject_refs for o in obs))

    def test_sql_nested_document_identifiers(self):
        obs = [o for o in self.ingestor.observations if o.resource_id == "search_1007"]
        self.assertTrue(any("diya.k4436@outlook.com" in o.subject_refs for o in obs))

    def test_screenshot_links_record_to_person(self):
        if self.ingestor.diagnostics.get("evidence_04", {}).get("status") != "parsed":
            self.skipTest("OCR not installed (pip install rapidocr-onnxruntime)")
        shot = [o for o in self.ingestor.observations if o.evidence_id == "evidence_04"]
        self.assertTrue(any(o.resource_id == "support_9538" and "user_11" in o.subject_refs for o in shot))
        # A list of several people links a record only to its own row: the lookalike stays apart.
        search = [o for o in self.ingestor.observations if o.evidence_id == "evidence_09" and o.resource_id == "search_1874"]
        self.assertTrue(search and all("user_13" not in o.subject_refs for o in search))


class TestRules(unittest.TestCase):
    def test_rules_file_drives_actions(self):
        from code.policy.rules import load_rules, operations, is_violation
        rules = load_rules(DATASET / "deletion_rules.csv")
        self.assertEqual(operations("SUPPORT_ATTACHMENT", rules)[1], "DELETE_RECORD")
        self.assertEqual(operations("SUPPORT_MESSAGE", rules)[1], "REDACT_RECORD")
        self.assertEqual(operations("SECURITY_AUDIT_LOG", rules), (None, None, "VERIFY_RECORD_PRESENT"))
        self.assertTrue(is_violation("BACKUP_ARCHIVE", "ACTIVE", rules))
        self.assertFalse(is_violation("LEGAL_HOLD_RECORD", "PRESENT", rules))


if __name__ == "__main__":
    unittest.main()
