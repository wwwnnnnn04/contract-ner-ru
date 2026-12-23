import unittest

from evaluate_pilot import evaluate
from experiment import check_splits, load_records, rule_answers, score
from ner_data import PILOT


def record(rid, text, **metadata):
    return {"id": rid, "text": text, "entities": [], **metadata}


class ExperimentTest(unittest.TestCase):
    def test_duplicates(self):
        for other in (record(2, " АКТ  выполнен "), record(1, "другой текст")):
            with self.subTest(other=other), self.assertRaises(ValueError):
                check_splits(train=[record(1, "Акт выполнен"), other])

    def test_related_items_only_within_one_split(self):
        for key in ("template_family", "source_id"):
            a = record(1, "первый", **{key: "x"})
            b = record(2, "второй", **{key: "x"})
            check_splits(train=[a, b])
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, key):
                check_splits(train=[a], validation=[b])

    def test_pilot_cannot_be_test(self):
        row = load_records(PILOT)[0]
        with self.assertRaisesRegex(ValueError, "пилота"):
            check_splits(test=[record("new", "перефразировано", source_id=row["source_id"])])

    def test_split_label(self):
        with self.assertRaisesRegex(ValueError, "часть выборки"):
            check_splits(train=[record(1, "пример", split="test")])

    def test_extra_prediction_of_same_type(self):
        row = record("a", "ООО и ООО")
        row["entities"] = [{"start": 0, "end": 3, "label": "CUSTOMER", "text": "ООО"}]
        report, errors = score([row], [[("customer", 0, 3), ("customer", 6, 9)]])
        self.assertEqual(report["micro"]["f1"], 2 / 3)
        self.assertEqual([(e["error"], e["start"]) for e in errors], [("FP", 6)])

    def test_pilot_evaluators_agree(self):
        rows = load_records(PILOT)
        report, _ = score(rows, rule_answers(rows))
        counts, _ = evaluate(rows)
        for field, values in counts.items():
            for kind in ("TP", "FP", "FN"):
                self.assertEqual(report[field][kind.lower()], values[kind])
