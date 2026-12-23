"""Сравнение четырёх полей baseline с символьной разметкой пилота."""

import argparse
import csv
import json
from collections import Counter
from pathlib import Path

from baseline import extract_spans

PILOT = Path(__file__).resolve().parent / "data" / "contracts_pilot_100.jsonl"
FIELDS = ("customer", "contractor", "amount", "deadline")


def metrics(counts):
    tp, fp, fn = counts["TP"], counts["FP"], counts["FN"]
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else 0.0
    return precision, recall, f1


def answer_columns(text, span):
    if span is None:
        return "", "", ""
    start, end = span
    return text[start:end], start, end


def evaluate(records, predict=extract_spans):
    counts = {field: Counter() for field in FIELDS}
    differences = []
    for record in records:
        text = record["text"]
        expected = {}
        for entity in record["entities"]:
            field = entity["label"].lower()
            if field in ("payment_terms", "acceptance_terms"):
                continue
            start, end = entity["start"], entity["end"]
            if field not in FIELDS or field in expected:
                raise ValueError(f"{record['id']}: неизвестная или повторная метка {field}")
            if not (0 <= start < end <= len(text)) or text[start:end] != entity["text"]:
                raise ValueError(f"{record['id']}: неверные границы {field}")
            expected[field] = (start, end)

        predicted = predict(text)
        for field in FIELDS:
            gold, pred = expected.get(field), predicted[field]
            if gold == pred:
                if gold is not None:
                    counts[field]["TP"] += 1
                continue
            # Неточное совпадение даёт и пропуск эталона, и лишнее предсказание.
            if gold is not None:
                counts[field]["FN"] += 1
            if pred is not None:
                counts[field]["FP"] += 1
            differences.append((
                record["id"], field, *answer_columns(text, gold), *answer_columns(text, pred),
            ))
    return counts, differences


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path, help="Сохранить все расхождения в новый CSV")
    args = parser.parse_args()
    with PILOT.open(encoding="utf-8") as stream:
        records = [json.loads(line) for line in stream]
    counts, differences = evaluate(records)
    print(f"Пилот, записей: {len(records)}. Сравнение по типу и границам [start, end).")
    print("Поле          TP  FP  FN  Precision  Recall      F1")
    counts["micro"] = sum(counts.values(), Counter())
    for name, row in counts.items():
        precision, recall, f1 = metrics(row)
        print(f"{name:12} {row['TP']:3} {row['FP']:3} {row['FN']:3}"
              f"  {precision:9.4f}  {recall:.4f}  {f1:.4f}")
    print(f"Расхождений: {len(differences)}, записей с ними: {len({d[0] for d in differences})}")
    if args.csv:
        if args.csv.exists():
            parser.error(f"Файл {args.csv} уже существует. Укажите новое имя.")
        with args.csv.open("x", encoding="utf-8-sig", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(("id", "field", "expected", "expected_start", "expected_end",
                             "predicted", "predicted_start", "predicted_end"))
            writer.writerows(differences)


if __name__ == "__main__":
    main()
