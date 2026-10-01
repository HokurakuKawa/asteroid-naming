import json
import unittest
from pathlib import Path


CATALOG = Path(__file__).parents[1] / "site" / "data" / "catalog.json"


class FinalCatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.payload = json.loads(CATALOG.read_text(encoding="utf-8"))
        cls.by_number = {item["n"]: item for item in cls.payload["items"]}

    def test_every_record_has_final_category_evidence_level_and_status(self):
        self.assertEqual(len(self.payload["items"]), 26519)
        for item in self.payload["items"]:
            self.assertNotIn(item.get("reason"), {"未知", "其他/待人工编码"})
            self.assertTrue(item.get("reason"))
            self.assertTrue(item.get("el"))
            self.assertTrue(item.get("ost"))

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
        }
        for number, category in expected.items():
            self.assertEqual(self.by_number[number]["reason"], category)

    def test_jpl_matches_are_number_exact(self):
        for item in self.payload["items"]:
            if item.get("jqs") == "ok":
                self.assertEqual(item.get("jdes"), str(item["n"]))
                self.assertTrue(str(item.get("jspk", "")).isdigit())
                self.assertTrue(item.get("jv"))
                self.assertTrue(item.get("jhash"))


if __name__ == "__main__":
    unittest.main()
