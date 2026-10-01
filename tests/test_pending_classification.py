import unittest
import io
import json
import tempfile
import urllib.error
from pathlib import Path
from unittest import mock

from scripts.classify_pending_with_review import category_first, category_review
from scripts.supplement_pending_from_jpl import fetch_jpl, strong_arbiter, validate_jpl


class PendingClassificationTests(unittest.TestCase):
    def assert_agreement(self, text, expected):
        self.assertEqual(category_first(text)[0], expected)
        self.assertEqual(category_review(text)[0], expected)

    def test_explicit_mythological_person(self):
        self.assert_agreement("Named after the Greek goddess Athena.", "神话人物")

    def test_explicit_place(self):
        self.assert_agreement("Named for the ancient city and port of Massalia.", "地理地名")

    def test_administrative_naming_note_is_not_source_evidence(self):
        self.assertEqual(category_first("The name is due to Professor Argelander."), (None, ""))
        self.assertEqual(category_review("The name was proposed by the discoverer."), (None, ""))

    def test_structured_place_description(self):
        self.assert_agreement("ancient city of Ionia, in modern-day Turkey (ancient city)", "地理地名")

    def test_known_false_conflicts_are_resolved(self):
        self.assert_agreement("Name of the chief port in East Africa.", "地理地名")
        self.assert_agreement("Named for the state in northeast Africa.", "地理地名")
        self.assert_agreement(
            "Named for Georges Van Biesbroeck in recognition of devoted service to astronomy.",
            "人物纪念",
        )
        self.assert_agreement("Polyhymnia is the mythological muse of poetry.", "神话人物")

    def test_arbiter_prefers_explicit_mythology(self):
        category, evidence = strong_arbiter(
            "Europa was a daughter of Agenor in Greek mythology.", "人物纪念", "神话人物"
        )
        self.assertEqual(category, "神话人物")
        self.assertEqual(evidence, "mythology")

    def test_jpl_number_validation(self):
        validate_jpl(433, {
            "signature": {"version": "1.3"},
            "object": {"des": "433", "spkid": "2000433", "kind": "an"},
            "discovery": {},
        })
        with self.assertRaises(ValueError):
            validate_jpl(433, {
                "signature": {"version": "1.3"},
                "object": {"des": "434", "spkid": "2000434", "kind": "an"},
                "discovery": {},
            })

    def test_structured_mythical_place(self):
        from scripts.classify_pending_with_review import structured_first, structured_review
        record = {"type": "fictional mountain", "description": "mountainous district"}
        self.assertEqual(structured_first(record)[0], "神话与宗教")
        self.assertEqual(structured_review(record)[0], "神话与宗教")

    def test_structured_mythological_character_beats_human_word(self):
        from scripts.classify_pending_with_review import structured_first, structured_review
        record = {
            "type": "fictional human | mythological Greek character",
            "description": "Phoenician character in Greek mythology, daughter of Agenor",
        }
        self.assertEqual(structured_first(record)[0], "神话人物")
        self.assertEqual(structured_review(record)[0], "神话人物")

    def test_jpl_retry_and_cache_resume(self):
        payload = {
            "signature": {"version": "1.3"},
            "object": {"des": "433", "spkid": "2000433", "kind": "an"},
            "discovery": {"citation": "Named for Eros."},
        }
        response = io.BytesIO(json.dumps(payload).encode("utf-8"))
        with tempfile.TemporaryDirectory() as folder:
            cache = Path(folder)
            with mock.patch(
                "scripts.supplement_pending_from_jpl.urllib.request.urlopen",
                side_effect=[urllib.error.URLError("temporary"), response],
            ) as request, mock.patch("scripts.supplement_pending_from_jpl.time.sleep"):
                number, data, error = fetch_jpl(433, cache)
            self.assertEqual((number, error), (433, None))
            self.assertEqual(data["object"]["spkid"], "2000433")
            self.assertEqual(request.call_count, 2)

            with mock.patch("scripts.supplement_pending_from_jpl.urllib.request.urlopen") as request:
                _, cached, error = fetch_jpl(433, cache)
            self.assertIsNone(error)
            self.assertEqual(cached, payload)
            request.assert_not_called()


if __name__ == "__main__":
    unittest.main()
