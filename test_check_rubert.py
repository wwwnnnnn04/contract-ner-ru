import unittest

from check_rubert import IGNORE, TAGS, bio_labels, decode_spans, encode_record


class AlignmentTest(unittest.TestCase):
    def test_subwords_and_special_tokens(self):
        offsets = [(0, 0), (0, 3), (4, 6), (7, 9), (9, 12), (0, 0)]
        labels = bio_labels(offsets, {"deadline": (4, 12)})
        self.assertEqual(labels, [IGNORE, 0, TAGS.index("B-deadline"),
                                  TAGS.index("I-deadline"), TAGS.index("I-deadline"), IGNORE])
        self.assertEqual(decode_spans(offsets, labels), [("deadline", 4, 12)])

    def test_repeated_predictions_are_preserved(self):
        labels = [TAGS.index("B-amount")] * 2
        self.assertEqual(decode_spans([(0, 4), (5, 9)], labels),
                         [("amount", 0, 4), ("amount", 5, 9)])

    def test_boundaries_inside_a_token_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "границами токенов"):
            bio_labels([(0, 5)], {"customer": (1, 5)})

    def test_overlapping_spans_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "Пересечение"):
            bio_labels([(0, 3), (4, 8)], {"customer": (0, 8), "amount": (4, 8)})

    def test_long_text_is_not_silently_truncated(self):
        def tokenizer(text, return_offsets_mapping, truncation):
            self.assertFalse(truncation)
            return {"offset_mapping": [(0, 0), (0, 3), (0, 0)]}

        record = {"id": "long", "text": "акт", "entities": []}
        with self.assertRaisesRegex(ValueError, "long.*лимите 2"):
            encode_record(record, tokenizer, max_length=2)
