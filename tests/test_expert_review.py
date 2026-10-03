import json
import unittest
from pathlib import Path

from scripts.expert_review_all_names import arbitrate, profile_a, profile_b


CATALOG = Path(__file__).parents[1] / "site" / "data" / "catalog.json"


class LegacyRuleCandidateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        payload = json.loads(CATALOG.read_text(encoding="utf-8"))
        cls.by_number = {item["n"]: item for item in payload["items"]}

    def classify(self, number):
        item = self.by_number[number]
        text = " ".join(filter(None, [item.get("c"), item.get("oe")]))
        a = profile_a(text, item["name"])
        b = profile_b(text, item["name"])
        return a, b, arbitrate(text, item["name"], a, b, item.get("reason"))

    def test_people_are_not_their_observatories_or_fields(self):
        for number in (1510, 1515, 1586, 1631, 1726, 1781):
            a, b, final = self.classify(number)
            self.assertEqual(a["category"], "人物纪念")
            self.assertEqual(b["category"], "人物纪念")
            self.assertEqual(final["category"], "人物纪念")

    def test_institutions_and_places(self):
        expected = {
            2104: "机构与团体", 2672: "地理地名", 3344: "地理地名",
            2209: "地理地名", 847420: "机构与团体", 875129: "机构与团体", 858332: "地理地名",
        }
        for number, category in expected.items():
            _, _, final = self.classify(number)
            self.assertEqual(final["category"], category)

    def test_family_dedications_are_people(self):
        for number in (1665, 1733):
            a, b, final = self.classify(number)
            self.assertEqual(a["category"], "人物纪念")
            self.assertEqual(b["category"], "人物纪念")
            self.assertEqual(final["category"], "人物纪念")

    def test_mythological_boundaries(self):
        expected = {33: "神话人物", 42: "人物纪念", 44: "神话与宗教", 48: "神话人物", 52: "神话人物"}
        for number, category in expected.items():
            _, _, final = self.classify(number)
            self.assertEqual(final["category"], category)

    def test_same_category_with_different_entities_is_not_blind_agreement(self):
        a = {"category": "人物纪念", "namesake": "Alice Example", "type": "现实人物", "flags": []}
        b = {"category": "人物纪念", "namesake": "Bob Example", "type": "现实人物", "flags": []}
        final = arbitrate("Named for Alice Example, an astronomer.", "Example", a, b, None)
        self.assertNotEqual(final["path"], "blind-agreement")


if __name__ == "__main__":
    unittest.main()
