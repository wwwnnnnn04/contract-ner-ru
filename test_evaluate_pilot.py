import unittest
from collections import Counter

from evaluate_pilot import evaluate, metrics
from ner_data import FIELDS


def record(text, label, value):
    start = text.index(value)
    return {
        "id": "example", "text": text,
        "entities": [{"label": label, "text": value, "start": start, "end": start + len(value)}],
    }


class PilotEvaluationTest(unittest.TestCase):
    def test_same_amount_at_another_position_is_not_a_match(self):
        text = "Аванс — 50 рублей. Цена договора — 50 рублей."
        row = record(text, "AMOUNT", "50 рублей")
        counts, differences = evaluate([row])
        self.assertEqual(counts["amount"], Counter(FP=1, FN=1))
        self.assertEqual(differences[0][6], text.rindex("50 рублей"))

    def test_partial_deadline_is_one_difference_and_two_metric_errors(self):
        term = "в течение 9 рабочих дней с даты получения материалов"
        row = record(f"Услуги оказаны {term}.", "DEADLINE", term)

        def partial_prediction(text):
            start = text.index("в течение")
            result = dict.fromkeys(FIELDS)
            result["deadline"] = (start, start + len("в течение 9 рабочих дней"))
            return result

        counts, differences = evaluate([row], predict=partial_prediction)
        self.assertEqual(counts["deadline"], Counter(FP=1, FN=1))
        self.assertEqual(len(differences), 1)
        self.assertEqual(differences[0][5], "в течение 9 рабочих дней")

    def test_role_matters(self):
        row = record("Заказчик — ООО «Лён».", "CONTRACTOR", "ООО «Лён»")
        counts, _ = evaluate([row])
        self.assertEqual(counts["customer"], Counter(FP=1))
        self.assertEqual(counts["contractor"], Counter(FN=1))

    def test_empty_fields_and_extra_labels_do_not_inflate_scores(self):
        clause = "Аванс — 100 рублей до 1 марта."
        rows = [record(clause, "PAYMENT_TERMS", clause),
                record("Цена договора — 800 рублей.", "AMOUNT", "800 рублей")]
        counts, differences = evaluate(rows)
        self.assertEqual(sum(counts.values(), Counter()), Counter(TP=1))
        self.assertEqual(differences, [])

    def test_metrics(self):
        self.assertEqual(metrics(Counter()), (0, 0, 0))
        self.assertEqual(metrics(Counter(TP=3, FP=1, FN=2)), (0.75, 0.6, 2 / 3))

    def test_inconsistent_annotation(self):
        row = record("Цена договора — 800 рублей.", "AMOUNT", "800 рублей")
        row["entities"][0]["end"] -= 1
        with self.assertRaises(ValueError):
            evaluate([row])
