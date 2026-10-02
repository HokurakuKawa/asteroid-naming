import json
import unittest
from pathlib import Path


ROOT = Path(__file__).parents[1]


class ChinaNameReviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.audit = json.loads((ROOT / "data/china_name_overrides.json").read_text(encoding="utf-8"))
        cls.catalog = json.loads((ROOT / "site/data/catalog.json").read_text(encoding="utf-8"))
        cls.by_number = {int(item["n"]): item for item in cls.catalog["items"]}
        cls.audit_by_page = {int(item["page_number"]): item for item in cls.audit}

    def test_all_page_numbers_have_audit_outcomes(self):
        self.assertEqual(len(self.audit), 785)
        self.assertEqual(len(self.audit_by_page), 785)
        self.assertEqual({r["match_status"] for r in self.audit}, {"matched", "add", "conflict", "page-error"})
        self.assertTrue(all(r.get("china_source_hash") for r in self.audit))

    def test_people_are_not_replaced_by_employers_or_fields(self):
        for number in (3171, 3462, 7683, 21064, 278986, 325136, 7853, 9512, 9517, 31012, 361712):
            self.assertEqual(self.by_number[number]["reason"], "人物纪念", number)
            self.assertEqual(self.by_number[number]["fs"], "已证实", number)

    def test_directly_named_institutions(self):
        for number in (3494, 4562, 526460, 551082):
            self.assertEqual(self.by_number[number]["reason"], "机构与团体", number)
        self.assertIn("植物保种中心", self.by_number[526460]["origin"])

    def test_three_jpl_confirmed_additions(self):
        expected = {
            20150: ("Changshuhong", "20020150"),
            20179: ("Huangtianyi", "20020179"),
            703111: ("Leejungpin", "20703111"),
        }
        for number, (name, spkid) in expected.items():
            item = self.by_number[number]
            self.assertEqual(item["name"], name)
            self.assertEqual(item["jdes"], str(number))
            self.assertEqual(item["jspk"], spkid)
            self.assertTrue(item["jc"])
            self.assertEqual(item["reason"], "人物纪念")

    def test_page_error_and_conflicts_do_not_overwrite_official_objects(self):
        self.assertNotIn(204893, self.by_number)
        self.assertEqual(self.by_number[204839]["name"], "Suzhouyuanlin")
        self.assertEqual(self.audit_by_page[204893]["n"], 204839)
        self.assertEqual(self.audit_by_page[204893]["match_status"], "page-error")
        self.assertEqual(self.by_number[2718]["name"], "Handley")
        self.assertEqual(self.by_number[4476]["name"], "Bernstein")
        self.assertFalse(self.audit_by_page[2718]["override_allowed"])
        self.assertFalse(self.audit_by_page[4476]["override_allowed"])

    def test_auxiliary_sources_are_safe_and_never_raise_uncited_rows_to_confirmed(self):
        for record in self.audit:
            for source in record.get("supporting_sources", []):
                self.assertTrue(source["url"].startswith(("http://", "https://")))
            if record.get("override_allowed") and not record.get("official_citation"):
                self.assertLess(record["confidence"], 80)
                self.assertNotEqual(record["status"], "已证实")


if __name__ == "__main__":
    unittest.main()
