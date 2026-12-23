"""Данные и строгая оценка для сравнения двух алгоритмов на одних записях."""

import hashlib
import json
from collections import Counter
from pathlib import Path

from baseline import extract_spans
from evaluate_pilot import metrics
from ner_data import FIELDS, PILOT, gold_spans


def load_records(path):
    with Path(path).open(encoding="utf-8-sig") as stream:
        rows = [json.loads(line) for line in stream if line.strip()]
    if not rows:
        raise ValueError(f"{path}: нет записей")
    return rows


def fingerprint(rows):
    serialized = json.dumps(rows, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def check_splits(**splits):
    """Проверить отдельные JSONL. Названия семейств должны быть согласованы авторами."""
    seen = {}
    pilot = load_records(PILOT)
    pilot_ids = {str(r["source_id"]) for r in pilot}
    pilot_texts = {" ".join(r["text"].casefold().split()) for r in pilot}
    for split, rows in splits.items():
        if not rows:
            raise ValueError(f"{split}: нет записей")
        for row in rows:
            rid = str(row["id"])
            text = " ".join(row["text"].casefold().split())
            if not text or not rid.strip():
                raise ValueError(f"{split}: пустой текст или id")
            declared = row.get("split", split)
            if declared != split and not (split == "validation" and declared == "val"):
                raise ValueError(f"{rid}: неверная часть выборки")
            gold_spans(row)
            keys = {"id": rid, "text": text}
            for key in ("source_id", "template_family"):
                if row.get(key) is not None:
                    keys[key] = str(row[key])
            if split == "test" and (keys.get("source_id") in pilot_ids or text in pilot_texts
                                    or row.get("schema_version") == "pilot-conditions-v1"):
                raise ValueError(f"{rid}: в test попал источник пилота")
            for key, value in keys.items():
                previous = seen.get((key, value))
                if previous and (previous != split or key in ("id", "text")):
                    raise ValueError(f"{rid}: повтор {key} в {previous} и {split}")
                seen[key, value] = split


def rule_answers(rows):
    return [[(field, *span) for field, span in extract_spans(row["text"]).items()
             if span is not None] for row in rows]


def score(rows, predictions):
    """За каждое лишнее выделение начисляется FP, даже при верном первом ответе."""
    if len(rows) != len(predictions):
        raise ValueError("Разное число документов и ответов")
    totals = {field: Counter() for field in FIELDS}
    errors = []
    for row, answers in zip(rows, predictions):
        gold = {(field, *span) for field, span in gold_spans(row).items()}
        predicted = set(answers)
        for span in sorted(gold | predicted):
            field, start, end = span
            if span not in gold:
                kind = "FP"
            elif span not in predicted:
                kind = "FN"
            else:
                kind = "TP"
            totals[field][kind] += 1
            if kind != "TP":
                errors.append({"id": row["id"], "field": field, "error": kind,
                               "start": start, "end": end, "text": row["text"][start:end]})
    totals["micro"] = sum(totals.values(), Counter())
    report = {}
    for field, counts in totals.items():
        precision, recall, f1 = metrics(counts)
        report[field] = {"tp": counts["TP"], "fp": counts["FP"], "fn": counts["FN"],
                         "precision": precision, "recall": recall, "f1": f1}
    return report, errors
