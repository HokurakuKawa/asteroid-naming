import unittest

from scripts.enrich_name_origins import classify


class NameOriginTests(unittest.TestCase):
    def test_ceres_uses_curated_mythology(self):
        result = classify({"n": 1, "name": "Ceres", "c": None, "reason": "未知"})
        self.assertEqual(result["reason"], "神话人物")
        self.assertEqual(result["origin_status"], "已判定")

    def test_explicit_goddess_is_mythic_person(self):
        result = classify({
            "n": 2462,
            "c": "Named for a Roman goddess of fortune, worshiped mainly in the region that is now the Netherlands.",
            "reason": "地理地名",
        })
        self.assertEqual(result["reason"], "神话人物")

    def test_myth_mentioned_in_place_citation_does_not_override_place(self):
        result = classify({
            "n": 2059,
            "c": "Baboquivari is a mountain sacred to the mythological hero I'itoi.",
            "reason": "地理地名",
            "rc": 0.9,
        })
        self.assertEqual(result["reason"], "地理地名")

    def test_no_citation_stays_pending(self):
        result = classify({"n": 999999, "c": None, "reason": "未知"})
        self.assertEqual(result["origin_status"], "待复核")
        self.assertEqual(result["origin_confidence"], 0.0)


if __name__ == "__main__":
    unittest.main()
