"""Общая схема для правил и классификации токенов."""

from pathlib import Path

PILOT = Path(__file__).resolve().parent / "data" / "contracts_pilot_100.jsonl"
FIELDS = ("customer", "contractor", "amount", "deadline")


def gold_spans(record):
    """Проверить и выбрать только согласованные типы из разметки."""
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
    return expected
