import copy
import json
import unittest
from pathlib import Path


ROOT = Path(__file__).parents[1]
CATALOG = ROOT / "site" / "data" / "catalog.json"

import sys
sys.path.insert(0, str(ROOT / "scripts"))
from reclassify_name_languages import classify, reclassify  # noqa: E402


class NameLanguageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.payload = json.loads(CATALOG.read_text(encoding="utf-8"))
        cls.by_number = {item["n"]: item for item in cls.payload["items"]}

    def test_every_record_has_auditable_language_result(self):
        self.assertEqual(len(self.payload["items"]), 26522)
        for item in self.payload["items"]:
            self.assertTrue(item.get("lang"))
            self.assertIsInstance(item.get("le"), str)
            self.assertTrue(item.get("language_method"))
            self.assertIn(item.get("language_review_status"), {"直接证据", "推定", "未确定"})
            self.assertGreaterEqual(item.get("lc"), 0)
            self.assertLessEqual(item.get("lc"), 1)

    def test_people_are_included(self):
        people = [item for item in self.payload["items"] if item.get("reason") == "人物纪念"]
        classified = [item for item in people if item.get("lang") != "无法确定"]
        self.assertGreater(len(classified), 2500)
        self.assertTrue(all("人名或姓氏" in item["lex"] for item in people))

    def test_representative_cases(self):
        expected = {
            1: "拉丁语",
            20: "古希腊语",
            25: "古希腊语",
            1125: "英语",
            1839: "意大利语",
            7264: "日语",
            469219: "夏威夷语",
        }
        for number, language in expected.items():
            with self.subTest(number=number):
                self.assertEqual(self.by_number[number]["lang"], language)

    def test_reclassification_is_idempotent(self):
        sample = {"schema": self.payload["schema"], "items": copy.deepcopy(self.payload["items"][:20])}
        once = reclassify(sample)
        self.assertEqual(reclassify(copy.deepcopy(once)), once)

    def test_classifier_does_not_use_citation_language_as_name_language(self):
        item = {"name": "Example", "reason": "其他", "c": "This citation is written in English."}
        self.assertEqual(classify(item)["language"], "无法确定")


if __name__ == "__main__":
    unittest.main()
