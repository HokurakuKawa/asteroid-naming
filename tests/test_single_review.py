import copy
import hashlib
import json
import unittest
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).parents[1]
CATALOG = ROOT / "site" / "data" / "catalog.json"
BATCHES = sorted((ROOT / "data").glob("single_review_batch_*.json"))

import sys
sys.path.insert(0, str(ROOT / "scripts"))
from apply_single_reviews import (  # noqa: E402
    CONFIRMED_BASELINE_SHA256, EXPECTED_CONFIRMED, EXPECTED_TARGETS,
    apply_reviews, load_batch, semantic_hash,
)


class SingleReaderReviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if len(BATCHES) != 2 or not all(path.exists() for path in BATCHES):
            raise unittest.SkipTest("single-reader batches are still being generated")
        cls.catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
        cls.confirmed_before = [x for x in cls.catalog["items"] if x.get("fs") == "已证实" and "single_review" not in x]
        replay = any("single_review" in x for x in cls.catalog["items"])
        cls.target_numbers = ({x["n"] for x in cls.catalog["items"] if "single_review" in x} if replay
                              else {x["n"] for x in cls.catalog["items"] if x.get("fs") != "已证实"})
        cls.result = apply_reviews(copy.deepcopy(cls.catalog), [(p, load_batch(p)) for p in BATCHES])
        cls.by_number = {x["n"]: x for x in cls.result["items"]}

    def test_frozen_confirmed_baseline_is_unchanged(self):
        self.assertEqual(len(self.confirmed_before), EXPECTED_CONFIRMED)
        self.assertEqual(semantic_hash(self.confirmed_before), CONFIRMED_BASELINE_SHA256)
        confirmed_after = [self.by_number[x["n"]] for x in self.confirmed_before]
        self.assertEqual(semantic_hash(confirmed_after), CONFIRMED_BASELINE_SHA256)

    def test_all_targets_have_one_single_review(self):
        self.assertEqual(len(self.target_numbers), EXPECTED_TARGETS)
        for number in self.target_numbers:
            item = self.by_number[number]
            self.assertIn("single_review", item)
            self.assertIn(item["dm"], {"single-reading", "single-reading-abstained"})

    def test_review_fields_drive_final_fields(self):
        for number in self.target_numbers:
            item = self.by_number[number]
            review = item["single_review"]
            self.assertEqual(item["reason"], review["category"])
            self.assertEqual(item["origin"], review["namesake"])
            self.assertEqual(item["namesake_type"], review["namesake_type"])
            self.assertEqual(item["fr"], review["reason_zh"])
            self.assertEqual(item["cs"], review["confidence"])
            self.assertEqual(item["eg"], review["evidence_grade"])

    def test_old_multi_agent_audit_is_preserved(self):
        before = {x["n"]: x for x in self.catalog["items"]}
        for number in self.target_numbers:
            for key in ("a1d", "a2d", "a3d"):
                self.assertEqual(self.by_number[number].get(key), before[number].get(key))

    def test_evidence_hash_matches_decisive_excerpt(self):
        for number in self.target_numbers:
            item = self.by_number[number]
            excerpt = item["single_review"]["decisive_evidence"]
            expected = hashlib.sha256(excerpt.encode("utf-8")).hexdigest() if excerpt else None
            self.assertEqual(item["evidence_hash"], expected)

    def test_human_reading_boundary_cases(self):
        expected = {
            # A person's employer, field or achievement is not the namesake.
            2013: "人物纪念", 6435: "人物纪念", 6670: "人物纪念", 7208: "人物纪念",
            # The directly named society and choir remain organizations.
            1626: "机构与团体", 5804: "机构与团体",
            # Mythic people take precedence over the literary work or domain around them.
            1705: "神话人物", 2597: "神话人物", 2598: "神话人物", 13184: "神话人物",
            30698: "神话人物", 113390: "神话人物", 162011: "神话人物",
            # Fictional characters and cultural artefacts stay under culture and art.
            8345: "文化与艺术", 17746: "文化与艺术", 17759: "文化与艺术",
            # A launch site or mythic etymology does not replace the directly named place.
            8866: "地理地名", 78118: "地理地名",
        }
        for number, category in expected.items():
            with self.subTest(number=number):
                self.assertEqual(self.by_number[number]["reason"], category)

        self.assertEqual(self.by_number[134340]["fs"], "低置信度推测")
        self.assertEqual(self.by_number[134340]["eg"], "E0")
        self.assertEqual(self.by_number[1125]["reason"], "地理地名")
        self.assertEqual(self.by_number[469219]["reason"], "其他")
        self.assertEqual(self.by_number[469219]["fs"], "低置信度推测")
        self.assertEqual(self.by_number[469219]["dm"], "single-reading")

    def test_application_is_idempotent(self):
        replayed = apply_reviews(copy.deepcopy(self.result), [(p, load_batch(p)) for p in BATCHES])
        self.assertEqual(replayed, self.result)

    def test_summary_counts_match_catalog(self):
        expected_all = Counter(x["fs"] for x in self.result["items"])
        expected_targets = Counter(self.by_number[n]["fs"] for n in self.target_numbers)
        self.assertEqual(self.result["expert_review"]["status_counts"], dict(expected_all))
        self.assertEqual(self.result["single_review"]["status_counts"], dict(expected_targets))


if __name__ == "__main__":
    unittest.main()
