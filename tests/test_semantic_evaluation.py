import json
import unittest
from pathlib import Path


ROOT = Path(__file__).parents[1]
EVAL = ROOT / "data" / "evaluation"


class SemanticEvaluationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.blind = json.loads((EVAL / "blind_eval_60.json").read_text(encoding="utf-8"))
        cls.reference = json.loads((EVAL / "reference_answers_60.json").read_text(encoding="utf-8"))
        cls.comparison = json.loads((EVAL / "legacy_vs_semantic_60.json").read_text(encoding="utf-8"))

    def test_blind_packet_has_fixed_development_and_holdout_sets(self):
        self.assertEqual(len(self.blind["records"]), 60)
        self.assertEqual(sum(x["split"] == "development" for x in self.blind["records"]), 40)
        self.assertEqual(sum(x["split"] == "holdout" for x in self.blind["records"]), 20)

    def test_blind_packet_contains_no_legacy_answers(self):
        forbidden = {"reason", "origin", "category", "confidence", "score", "status", "fs", "cs"}
        for record in self.blind["records"]:
            self.assertFalse(forbidden.intersection(record))
            self.assertEqual(set(record["raw_evidence"]), {
                "official_naming_citation", "discovery_date", "discovery_site", "discoverer",
                "catalog_source_url", "citation_sha256",
            })

    def test_reference_answers_keep_separate_evidence_statuses(self):
        self.assertEqual(len(self.reference["records"]), 60)
        valid = {"直接证据支持", "有依据的推断", "尚无法确定", "来源冲突"}
        for record in self.reference["records"]:
            self.assertEqual(set(record["evidence_status"]), {"namesake", "category", "language"})
            self.assertTrue(set(record["evidence_status"].values()) <= valid)
            self.assertIn("exact_deployment_id", record["model_info"])
            self.assertIn("supports", record["sources"][0])
            self.assertIn("accessed_in_this_review", record["sources"][0])

    def test_comparison_reports_quality_not_coverage(self):
        summary = self.comparison["summary"]["all"]
        self.assertEqual(summary["records"], 60)
        self.assertIn("object_accuracy", summary)
        self.assertIn("category_accuracy", summary)
        self.assertIn("language_accuracy", summary)
        self.assertGreater(summary["unsupported_confirmed"], 0)


if __name__ == "__main__":
    unittest.main()
