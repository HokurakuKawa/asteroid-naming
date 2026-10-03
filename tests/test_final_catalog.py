import json
import unittest
import urllib.parse
from pathlib import Path


CATALOG = Path(__file__).parents[1] / "site" / "data" / "catalog.json"


class FinalCatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.payload = json.loads(CATALOG.read_text(encoding="utf-8"))
        cls.by_number = {item["n"]: item for item in cls.payload["items"]}

    def test_every_record_has_final_category_evidence_level_and_status(self):
        self.assertEqual(len(self.payload["items"]), 26522)
        categories = {
            "人物纪念", "地理地名", "机构与团体", "科学与技术", "文化与艺术",
            "自然与生物", "事件与概念", "神话人物", "神话与宗教", "其他", "来源未考证",
        }
        statuses = {
            "已证实", "高度可信", "较可信", "最佳推断", "低置信度推测", "来源未考证", "双重来源",
        }
        for item in self.payload["items"]:
            self.assertIn(item.get("reason"), categories)
            self.assertIn(item.get("fs"), statuses)
            self.assertIn(item.get("eg"), {"E0", "E1", "E2", "E3", "E4"})
            self.assertIn(item.get("dm"), {"blind-agreement", "adjudicated", "prior-best-guess", "abstained", "expert-override", "curated-convention", "china-cross-review", "single-reading", "single-reading-abstained"})
            self.assertTrue(item.get("fr"))
            self.assertTrue(item.get("namesake_type"))
            self.assertGreaterEqual(item.get("cs"), 20)
            self.assertLessEqual(item.get("cs"), 99)
            self.assertTrue(item.get("agent_versions"))
            self.assertTrue(item.get("evidence_hash") or item.get("reason") == "来源未考证")

    def test_guesses_have_limits_and_alternatives(self):
        for item in self.payload["items"]:
            if item.get("fs") in {"最佳推断", "低置信度推测"}:
                self.assertIn("推测", item["fr"])
                self.assertTrue(item.get("alternatives"))

    def test_source_links_use_safe_protocols(self):
        for item in self.payload["items"]:
            self.assertIn(urllib.parse.urlparse(item["ou"]).scheme, {"http", "https"})

    def test_fixed_review_cases(self):
        expected = {
            33: "神话人物",
            42: "人物纪念",
            44: "神话与宗教",
            48: "神话人物",
            52: "神话人物",
            68: "神话人物",
            1428: "地理地名",
            1430: "地理地名",
            1781: "人物纪念",
            1510: "人物纪念",
            2104: "机构与团体",
            2209: "地理地名",
            2672: "地理地名",
            3344: "地理地名",
            847420: "机构与团体",
            875129: "机构与团体",
            858332: "地理地名",
            1125: "地理地名",
            469219: "其他",
        }
        for number, category in expected.items():
            self.assertEqual(self.by_number[number]["reason"], category)

    def test_conventional_early_names_are_confirmed(self):
        conventional = list(range(1, 20)) + [22, 23, 24, 26, 27, 28, 29, 30, 580]
        for number in conventional:
            item = self.by_number[number]
            self.assertEqual(item["fs"], "已证实")
            self.assertEqual(item["dm"], "curated-convention")
            self.assertGreaterEqual(item["cs"], 90)
            self.assertIn("约定俗成", item["fr"])

    def test_jpl_matches_are_number_exact(self):
        for item in self.payload["items"]:
            if item.get("jqs") == "ok":
                self.assertEqual(item.get("jdes"), str(item["n"]))
                self.assertTrue(str(item.get("jspk", "")).isdigit())
                self.assertTrue(item.get("jv"))
                self.assertTrue(item.get("jhash"))


if __name__ == "__main__":
    unittest.main()
