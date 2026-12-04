"""Проверка JSONL/CSV, границ разметки, пропусков и дубликатов."""

import argparse
import csv
import hashlib
import json
from collections import Counter
from pathlib import Path

from prepare_pilot import CASES, FIELDS, ROOT, VERSION, length_stats


def require(condition, message):
    if not condition:
        raise ValueError(message)


def validate(jsonl, csv_path, manifest_path):
    lines = jsonl.read_text(encoding="utf-8").splitlines()
    require(len(lines) == 100 and all(lines), "Ожидается ровно 100 непустых JSONL-строк")
    records = [json.loads(line) for line in lines]
    require(len({r["id"] for r in records}) == 100, "Повторяющиеся id")
    require(len({r["source_id"] for r in records}) == 100, "Повторяющиеся source_id")
    normalized = [" ".join(r["text"].split()).casefold() for r in records]
    require(len(set(normalized)) == 100, "Дубликаты текстов после нормализации пробелов и регистра")
    with csv_path.open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        require(reader.fieldnames == ["id", "text"] + list(FIELDS.values()), "Неверные колонки CSV")
        csv_rows = list(reader)
    require(len(csv_rows) == 100, "Ожидается 100 записей CSV")
    counts = Counter()
    missing = Counter()
    for record, csv_row in zip(records, csv_rows):
        rid, text = record["id"], record["text"]
        require(record["schema_version"] == VERSION, f"{rid}: неизвестная версия")
        require(record["case"] in CASES, f"{rid}: неизвестный сценарий")
        require("split" not in record, f"{rid}: пилот не должен объявляться независимым test")
        require(len(text) >= 600, f"{rid}: недостаточно контекста")
        require(csv_row["id"] == rid and csv_row["text"] == text, f"{rid}: CSV отличается от JSONL")
        previous_end = 0
        answers = {}
        for entity in record["entities"]:
            start, end, label = entity["start"], entity["end"], entity["label"]
            require(label in FIELDS, f"{rid}: неизвестная метка {label}")
            require(type(start) is int and type(end) is int and 0 <= start < end <= len(text), f"{rid}: неверные границы")
            require(start >= previous_end, f"{rid}: пересекающиеся или неотсортированные сущности")
            require(text[start:end] == entity["text"], f"{rid}: подстрока не совпадает с границами")
            require(entity["text"] == entity["text"].strip(), f"{rid}: пробелы по краям сущности")
            require(FIELDS[label] not in answers, f"{rid}: более одного значения {label}")
            if label.endswith("_TERMS"):
                require(entity["text"].endswith("."), f"{rid}: пункт должен включать финальную точку")
                require(len(entity["text"].split()) >= 8, f"{rid}: условие слишком короткое")
            answers[FIELDS[label]] = entity["text"]
            counts[label] += 1
            previous_end = end
        for label, column in FIELDS.items():
            require(csv_row[column] == answers.get(column, ""), f"{rid}: ответ {column} отличается между форматами")
            missing[label] += column not in answers
        case = record["case"]
        for label, column in FIELDS.items():
            if case == "missing_" + column:
                require(column not in answers, f"{rid}: поле {column} должно отсутствовать")
        if case == "no_target_entities":
            require(not answers, f"{rid}: отрицательный пример содержит целевую разметку")
        if case == "advance_without_total":
            require("amount" not in answers and "payment_terms" in answers, f"{rid}: аванс принят за полную цену")
        if case == "contract_validity_distractor":
            require("deadline" not in answers, f"{rid}: срок действия принят за срок услуг")
        if case == "amount_without_payment_terms":
            require("amount" in answers and "payment_terms" not in answers, f"{rid}: цена принята за порядок оплаты")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    require(manifest["schema_version"] == VERSION, "Версия паспорта не совпадает")
    require(manifest["output_records"] == 100, "Неверное количество в паспорте")
    require(manifest["purpose"] == "structure_pilot_not_final_test", "Неверное назначение набора")
    require(manifest["source_ids"] == [r["source_id"] for r in records], "Происхождение записей не совпадает с паспортом")
    case_counts = dict(Counter(r["case"] for r in records))
    require(case_counts == manifest["case_counts"], "Сценарии не совпадают с паспортом")
    example_path = jsonl.parent / "example.json"
    require(json.loads(example_path.read_text(encoding="utf-8")) == records[0], "JSON-пример не совпадает с первой записью")
    with (jsonl.parent / "pilot_template.csv").open(encoding="utf-8", newline="") as stream:
        template_reader = csv.DictReader(stream)
        require(template_reader.fieldnames == ["id", "text"] + list(FIELDS.values()), "Неверные колонки шаблона")
        templates = list(template_reader)
    require(len(templates) == 1, "В шаблоне должна быть одна демонстрационная запись")
    require(templates[0] == dict(csv_rows[0], id="demo-1"), "Шаблон не совпадает с первой записью")
    return {"records": 100, "entities": sum(counts.values()),
            "entity_counts": {label: counts[label] for label in FIELDS},
            "missing_counts": {label: missing[label] for label in FIELDS},
            "case_counts": case_counts, "exact_duplicate_texts": 0,
            "normalized_duplicate_texts": 0,
            "text_length_chars": length_stats([len(r["text"]) for r in records]),
            "text_length_words": length_stats([len(r["text"].split()) for r in records]),
            "jsonl_sha256": hashlib.sha256(jsonl.read_bytes()).hexdigest(),
            "csv_sha256": hashlib.sha256(csv_path.read_bytes()).hexdigest(),
            "human_review": manifest["human_review"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=ROOT / "data")
    args = parser.parse_args()
    stats = validate(args.data_dir / "contracts_pilot_100.jsonl", args.data_dir / "pilot.csv",
                     args.data_dir / "pilot_manifest.json")
    stored = json.loads((args.data_dir / "pilot_stats.json").read_text(encoding="utf-8"))
    for key, value in stats.items():
        require(stored.get(key) == value, f"Статистика устарела: {key}")
    print(json.dumps(stats, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
