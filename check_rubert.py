"""Проверка длины и обратимости BIO-разметки до обучения ruBert-base."""

import argparse
import json
from pathlib import Path
from statistics import mean

from ner_data import FIELDS, PILOT, gold_spans

MODEL = "ai-forever/ruBert-base"
REVISION = "05f37a2ca9e333fd18f30cd0c96c68d274793c69"
TAGS = ["O"] + [f"{prefix}-{field}" for field in FIELDS for prefix in ("B", "I")]
IGNORE = -100


def bio_labels(offsets, spans):
    """Размечаем все подслова. Спецтокены с пустыми границами исключаем из loss."""
    labels = [IGNORE if start == end else 0 for start, end in offsets]
    for field, (start, end) in spans.items():
        indices = [i for i, (a, b) in enumerate(offsets) if a < b and a < end and b > start]
        if not indices or offsets[indices[0]][0] != start or offsets[indices[-1]][1] != end:
            raise ValueError(f"{field} [{start}, {end}) не совпадает с границами токенов")
        for i in indices:
            if labels[i] != 0:
                raise ValueError(f"Пересечение разметки в токене {i}")
            prefix = "B" if i == indices[0] else "I"
            labels[i] = TAGS.index(f"{prefix}-{field}")
    return labels


def decode_spans(offsets, labels):
    """Восстановить все сущности, в том числе повторные предсказания одного типа."""
    if len(offsets) != len(labels):
        raise ValueError("Разное число токенов и меток")
    spans = []
    previous = None
    for (start, end), label in zip(offsets, labels):
        if start == end or label in (IGNORE, 0):
            previous = None
            continue
        prefix, field = TAGS[label].split("-", 1)
        if prefix == "I" and previous == field:
            spans[-1] = (field, spans[-1][1], end)
        else:
            spans.append((field, start, end))
        previous = field
    return spans


def encode_record(record, tokenizer, max_length):
    encoded = tokenizer(record["text"], return_offsets_mapping=True, truncation=False)
    offsets = encoded.pop("offset_mapping")
    if len(offsets) > max_length:
        raise ValueError(f"{record['id']}: {len(offsets)} токенов при лимите {max_length}")
    spans = gold_spans(record)
    try:
        encoded["labels"] = bio_labels(offsets, spans)
    except ValueError as exc:
        raise ValueError(f"{record['id']}: {exc}") from exc
    original = sorted((field, a, b) for field, (a, b) in spans.items())
    if sorted(decode_spans(offsets, encoded["labels"])) != original:
        raise ValueError(f"{record['id']}: потеря границ при обратном преобразовании")
    return encoded, offsets


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=PILOT)
    parser.add_argument("--model-dir", type=Path, help="Папка с vocab.txt и config.json для работы офлайн")
    args = parser.parse_args()
    from transformers import BertTokenizerFast

    if args.model_dir:
        folder = args.model_dir
    else:
        from huggingface_hub import snapshot_download
        folder = Path(snapshot_download(MODEL, revision=REVISION, allow_patterns=["config.json", "vocab.txt"]))
    config = json.loads((folder / "config.json").read_text(encoding="utf-8"))
    limit = config["max_position_embeddings"]
    tokenizer = BertTokenizerFast(vocab_file=str(folder / "vocab.txt"), do_lower_case=False)
    if tokenizer.vocab_size != config["vocab_size"]:
        raise ValueError("Размер словаря расходится с конфигурацией модели")

    lengths = []
    entities = 0
    with args.data.open(encoding="utf-8") as stream:
        for line in stream:
            encoded, offsets = encode_record(json.loads(line), tokenizer, limit)
            lengths.append(len(offsets))
            entities += sum(label != IGNORE and TAGS[label].startswith("B-") for label in encoded["labels"])
    if not lengths:
        parser.error("В файле нет записей")
    print(f"Записей: {len(lengths)}. Точно восстановлено сущностей: {entities}.")
    print(f"Токены с учётом спецтокенов: min={min(lengths)}, mean={mean(lengths):.2f}, "
          f"max={max(lengths)}, лимит={limit}.")


if __name__ == "__main__":
    main()
