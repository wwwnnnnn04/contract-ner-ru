"""Дообучение в Colab. Итоговый test открывается отдельным вызовом compare_test."""

import csv
import json
import subprocess
from pathlib import Path

import torch
import transformers
from torch.utils.data import DataLoader
from transformers import (AutoModelForTokenClassification, BertTokenizerFast,
                          DataCollatorForTokenClassification, set_seed)

from check_rubert import MODEL, REVISION, TAGS, decode_spans, encode_record
from experiment import check_splits, fingerprint, load_records, rule_answers, score
from ner_data import PILOT


def save_json(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def batches(encoded, tokenizer, batch_size, shuffle=False):
    return DataLoader([dict(inputs) for inputs, _ in encoded], batch_size=batch_size,
                      shuffle=shuffle, collate_fn=DataCollatorForTokenClassification(tokenizer))


@torch.inference_mode()
def predict(model, tokenizer, encoded, batch_size):
    model.eval()
    answers = []
    for batch in batches(encoded, tokenizer, batch_size):
        batch.pop("labels")
        logits = model(**batch.to(model.device)).logits
        for labels in logits.argmax(-1).cpu().tolist():
            offsets = encoded[len(answers)][1]
            answers.append(decode_spans(offsets, labels[:len(offsets)]))
    return answers


def fit(output, *, data_dir=None, epochs=5, batch_size=4, lr=3e-5, seed=42, outside_weight=0.1, model_dir=None):
    """Без data_dir выполняется только технический прогон на первых десяти записях."""
    demo = data_dir is None
    if demo:
        rows = load_records(PILOT)
        train, validation = rows[:8], rows[8:10]
        epochs = 4
    else:
        train = load_records(Path(data_dir) / "train.jsonl")
        validation = load_records(Path(data_dir) / "validation.jsonl")
    check_splits(train=train, validation=validation)
    if epochs < 1 or batch_size < 1 or lr <= 0 or outside_weight <= 0:
        raise ValueError("Проверьте число эпох, размер пакета и параметры обучения")
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    set_seed(seed)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    source = model_dir or MODEL
    options = {} if model_dir else {"revision": REVISION}
    model = AutoModelForTokenClassification.from_pretrained(
        source, **options, id2label=dict(enumerate(TAGS)),
        label2id={tag: i for i, tag in enumerate(TAGS)}, num_labels=len(TAGS)
    ).to(device)
    if model_dir:
        tokenizer = BertTokenizerFast(vocab_file=str(Path(model_dir) / "vocab.txt"), do_lower_case=False)
    else:
        tokenizer = BertTokenizerFast.from_pretrained(MODEL, **options, do_lower_case=False)
    limit = model.config.max_position_embeddings
    training = [encode_record(r, tokenizer, limit) for r in train]
    validation_data = [encode_record(r, tokenizer, limit) for r in validation]
    loader = batches(training, tokenizer, batch_size, shuffle=True)
    optimizer = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=0.01, foreach=False)
    # Большинство токенов вне сущностей. Вес O выбираем на validation.
    weights = torch.ones(len(TAGS), device=device)
    weights[TAGS.index("O")] = outside_weight
    criterion = torch.nn.CrossEntropyLoss(weight=weights, ignore_index=-100)
    commit = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    info = {"demo": demo, "model": str(source), "revision": None if model_dir else REVISION, "commit": commit,
            "seed": seed, "outside_weight": outside_weight, "epochs": epochs, "batch_size": batch_size, "lr": lr,
            "device": device, "torch": torch.__version__, "transformers": transformers.__version__,
            "train_sha256": fingerprint(train), "validation_sha256": fingerprint(validation),
            "train_size": len(train), "validation_size": len(validation), "history": []}
    best = -1
    for epoch in range(1, epochs + 1):
        model.train()
        losses = []
        for batch in loader:
            optimizer.zero_grad(set_to_none=True)
            batch = batch.to(device)
            labels = batch.pop("labels")
            logits = model(**batch).logits
            loss = criterion(logits.reshape(-1, len(TAGS)), labels.reshape(-1))
            if not torch.isfinite(loss):
                raise ValueError("Неконечное значение функции потерь")
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            optimizer.step()
            losses.append(loss.item())
        answers = predict(model, tokenizer, validation_data, batch_size)
        report, _ = score(validation, answers)
        result = {"epoch": epoch, "train_loss": sum(losses) / len(losses), **report["micro"]}
        info["history"].append(result)
        print("Проверка кода" if demo else "Validation", result, flush=True)
        if result["f1"] > best:
            best = result["f1"]
            info["best_epoch"] = epoch
            model.save_pretrained(output / "best", safe_serialization=True)
            tokenizer.save_pretrained(output / "best")
        save_json(output / "run.json", info)
    return info


def reload_best(output):
    folder = Path(output) / "best"
    model = AutoModelForTokenClassification.from_pretrained(folder)
    if [model.config.id2label[i] for i in range(len(TAGS))] != TAGS:
        raise ValueError("Схема меток модели отличается от текущей")
    tokenizer = BertTokenizerFast(vocab_file=str(folder / "vocab.txt"), do_lower_case=False)
    return model.to("cuda" if torch.cuda.is_available() else "cpu"), tokenizer


def compare_test(output, data_dir):
    """Сравнить сохранённую модель и правила после фиксации эксперимента."""
    output = Path(output)
    info = json.loads((output / "run.json").read_text(encoding="utf-8"))
    if info["demo"] or len(info["history"]) != info["epochs"]:
        raise ValueError("Для test нужен завершённый основной эксперимент")
    data_dir = Path(data_dir)
    train = load_records(data_dir / "train.jsonl")
    validation = load_records(data_dir / "validation.jsonl")
    if (fingerprint(train), fingerprint(validation)) != (info["train_sha256"], info["validation_sha256"]):
        raise ValueError("Train или validation изменились после обучения")
    test = load_records(data_dir / "test.jsonl")
    check_splits(train=train, validation=validation, test=test)
    model, tokenizer = reload_best(output)
    encoded = [encode_record(r, tokenizer, model.config.max_position_embeddings) for r in test]
    results = {"test_sha256": fingerprint(test), "test_size": len(test)}
    errors = []
    for name, answers in (("baseline", rule_answers(test)),
                          ("rubert", predict(model, tokenizer, encoded, info["batch_size"]))):
        results[name], mistakes = score(test, answers)
        errors.extend({"system": name, **row} for row in mistakes)
    with (output / "errors.csv").open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, fieldnames=["system", "id", "field", "error", "start", "end", "text"])
        writer.writeheader()
        writer.writerows(errors)
    save_json(output / "comparison.json", results)
    return results
