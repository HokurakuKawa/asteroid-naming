import unittest

from scripts.classify_pending_with_review import category_first, category_review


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


if __name__ == "__main__":
    unittest.main()
