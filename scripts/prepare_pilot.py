"""Подготовка пилотного набора из ста синтетических фрагментов.

Исходник только читается. Это шаблонная адаптация, а не модель извлечения.
"""

import argparse
import csv
import hashlib
import json
import random
import re
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VERSION = "pilot-conditions-v1"
FIELDS = {
    "CUSTOMER": "customer", "CONTRACTOR": "contractor", "AMOUNT": "amount",
    "DEADLINE": "deadline", "PAYMENT_TERMS": "payment_terms",
    "ACCEPTANCE_TERMS": "acceptance_terms",
}
CASES = (
    "complete", "reversed_parties", "advance_and_total", "signing_and_deadline",
    "missing_customer", "missing_contractor", "missing_amount", "missing_deadline",
    "missing_payment_terms", "missing_acceptance_terms", "amount_in_words",
    "relative_deadline", "service_period", "payment_date_distractor",
    "acceptance_period_distractor", "amount_without_payment_terms",
    "advance_without_total", "contract_validity_distractor", "unquoted_parties",
    "no_target_entities",
)
SERVICES = (
    "техническому обслуживанию офисного оборудования",
    "проведению маркетингового исследования", "бухгалтерскому сопровождению",
    "обучению персонала", "юридическому консультированию",
    "администрированию информационных систем", "уборке производственных помещений",
    "проведению аудита финансовой отчётности", "организации перевозки грузов",
    "разработке и сопровождению программного обеспечения",
)
NAMES = (
    "Лесная долина", "Речной квартал", "Лунный сад", "Медный лист",
    "Белая скала", "Тихая пристань", "Янтарный склон", "Сосновый бор",
    "Синий мост", "Вишнёвый двор", "Озёрный путь", "Липовая аллея",
    "Золотой ключ", "Горный ручей", "Солнечная поляна", "Летний ветер",
    "Зелёный берег", "Каменный двор", "Светлый горизонт", "Серебряный луг",
)
PAYMENTS = (
    "Заказчик перечисляет аванс {advance} в течение 3 рабочих дней после получения счёта; оставшаяся часть цены подлежит оплате в течение 5 рабочих дней после подписания акта.",
    "Оплата производится одним безналичным платежом в течение 7 календарных дней с даты подписания акта обеими сторонами.",
    "До начала услуг Заказчик оплачивает 30 % общей цены, оставшиеся 70 % перечисляет в течение 4 рабочих дней после приёмки.",
    "Расчёты осуществляются переводом на расчётный счёт Исполнителя: 50 % после выставления счёта и 50 % после подписания акта.",
    "Заказчик оплачивает оказанные услуги не позднее {payment_date} на основании счёта и подписанного акта.",
    "Предоплата не предусмотрена; окончательный расчёт производится в течение 10 банковских дней после получения подписанного акта и счёта.",
    "Авансовый платёж составляет {advance} и вносится после выставления счёта, остаток цены оплачивается в течение 6 рабочих дней после приёмки услуг.",
    "Вся согласованная цена перечисляется до начала оказания услуг в течение 2 рабочих дней после получения счёта.",
    "Платёж осуществляется в рублях на счёт Исполнителя в течение 5 рабочих дней после получения счёта; наличные расчёты не предусмотрены.",
    "Заказчик перечисляет 20 % цены при согласовании задания, а 80 % — не позднее 8 календарных дней после подписания акта.",
    "Стороны согласовали оплату после завершения услуг: Заказчик производит перевод в течение 3 банковских дней со дня получения оригинала счёта.",
    "Обязанность по оплате исполняется двумя равными платежами: первый — до начала услуг, второй — в течение 7 рабочих дней после передачи результата.",
)
ACCEPTANCES = (
    "Заказчик в течение {days} рабочих дней после получения акта подписывает его либо направляет мотивированный отказ с перечнем недостатков.",
    "Приёмка проводится по акту оказанных услуг: замечания направляются письменно в течение {days} календарных дней после передачи результата.",
    "Исполнитель направляет акт и отчёт по электронной почте, а Заказчик в течение {days} рабочих дней подтверждает приёмку либо сообщает о несоответствиях заданию.",
    "Результат считается принятым после подписания двустороннего акта; при обнаружении недостатков стороны составляют перечень необходимых исправлений.",
    "Заказчик проверяет результат в течение {days} рабочих дней со дня его передачи; при отсутствии замечаний в этот срок услуги считаются принятыми.",
    "Для приёмки Исполнитель передаёт отчёт и акт, после чего Заказчик в течение {days} календарных дней возвращает подписанный экземпляр или мотивированные возражения.",
    "Сдача результата оформляется актом через систему электронного документооборота; срок проверки Заказчиком составляет {days} рабочих дней с момента получения акта.",
    "Приёмка осуществляется совместной проверкой соответствия техническому заданию и завершается подписанием акта обеими сторонами.",
    "Выявленные при приёмке замечания фиксируются в письменном отказе; после устранения недостатков результат повторно предъявляется Заказчику для проверки.",
    "Заказчик направляет подписанный акт в течение {days} рабочих дней после получения результата; отказ должен содержать ссылки на невыполненные пункты задания.",
    "Основанием для приёмки служат отчёт и демонстрация результата; решение о принятии либо перечень замечаний Заказчик направляет в течение {days} календарных дней.",
    "После передачи результата стороны проводят сверку объёма услуг, а подтверждением приёмки является подписанный ими акт без замечаний.",
)
CONTEXTS = (
    "Объём услуг и перечень передаваемых материалов определяются техническим заданием; изменение задания оформляется письменным соглашением сторон.",
    "Взаимодействие по техническим вопросам осуществляется через назначенных представителей; переписка по заданию хранится вместе с материалами договора.",
    "Исходные материалы предоставляются в электронном виде, а вопросы по их содержанию стороны согласуют до начала соответствующего этапа услуг.",
    "Исполнитель самостоятельно определяет состав рабочей группы и использует собственные технические средства в пределах согласованного задания.",
    "Передаваемые результаты должны соответствовать согласованному перечню работ; дополнительные услуги оформляются отдельным соглашением.",
)


class Fragment:
    """Собирает текст и границы одновременно, без неоднозначного str.find."""

    def __init__(self):
        self.text = ""
        self.entities = []

    def add(self, text, label=None):
        start = len(self.text)
        self.text += text
        if label:
            self.entities.append({"start": start, "end": len(self.text),
                                  "label": label, "text": text})

    def paragraph(self, parts):
        if self.text:
            self.add("\n\n")
        for part in parts:
            if isinstance(part, tuple):
                self.add(*part)
            else:
                self.add(part)


def source_values(row):
    """Использует только однозначные роли; банки не становятся сторонами."""
    result = {}
    for entity in row["entities"]:
        if entity["label"] != "ORG":
            continue
        tail = row["text"][entity["end"]:entity["end"] + 150]
        role = re.match(r",?\s*именуем\w*\s+(?:в дальнейшем|далее)\s+«(Заказчик|Исполнитель)»,", tail)
        if role:
            result["customer" if role[1] == "Заказчик" else "contractor"] = entity["text"]
        preceding = row["text"][max(0, entity["start"] - 30):entity["start"]]
        if preceding.endswith("Реквизиты Исполнителя: "):
            result.setdefault("contractor", entity["text"])
    service = re.search(r"услуги по (.+?)(?: в соответствии|, а Заказчик)", row["text"])
    if service:
        result["service"] = service[1]
    contract = next((e["text"] for e in row["entities"] if e["label"] == "CONTRACT_NUM"), None)
    if contract:
        result["contract_number"] = contract
    # Полная цена только в явно обозначенном пункте, а не любой MONEY.
    for entity in row["entities"]:
        if entity["label"] == "MONEY":
            prefix = row["text"][max(0, entity["start"] - 60):entity["start"]]
            if re.search(r"(?:Общая стоимость услуг составляет|Цена Договора —|Стоимость услуг по Договору составляет)\s*$", prefix):
                result["amount"] = entity["text"]
                break
    return result


def make_record(source, index):
    rng = random.Random(20261204 + index)
    case = CASES[index % len(CASES)]
    values = source_values(source)
    customer = values.get("customer", f'ООО «{NAMES[(index * 7) % len(NAMES)]}»')
    contractor = values.get("contractor", f'АО «{NAMES[(index * 7 + 9) % len(NAMES)]}»')
    if customer == contractor:
        contractor = f'АО «{NAMES[(index * 7 + 9) % len(NAMES)]}»'
    if case == "unquoted_parties":
        customer = ("ИП Соловьёва Марина Игоревна", "АНО Центр деловых исследований",
                    "ООО Северный берег", "ИП Мельников Артём Сергеевич",
                    "общество с ограниченной ответственностью Тихий сад")[index // 20]
        contractor = ("ООО Техническая поддержка", "ИП Карпова Ольга Андреевна",
                      "АО Городские решения", "АНО Студия знаний",
                      "ИП Антонова Дарья Павловна")[index // 20]
    amount = values.get("amount", f"{rng.randrange(18, 240) * 1000:,}".replace(",", " ") + " рублей")
    if case == "amount_in_words":
        amount = ("сорок пять тысяч рублей", "двадцать восемь тысяч рублей",
                  "сто двадцать тысяч рублей", "шестьдесят тысяч рублей",
                  "девяносто пять тысяч рублей")[index // 20]
    signed = date(2026, 1, 12) + timedelta(days=index)
    finish = signed + timedelta(days=14 + rng.randrange(20))
    payment_date = (finish + timedelta(days=14)).strftime("%d.%m.%Y")
    advance = ("5 000 рублей", "10 000 рублей", "3 500 рублей", "2 000 рублей", "7 500 рублей")[index // 20]
    payment = PAYMENTS[(index * 7 + index // 12) % len(PAYMENTS)].format(advance=advance, payment_date=payment_date)
    if case == "advance_and_total":
        payment = PAYMENTS[0].format(advance="10 % полной цены")
    if case == "advance_without_total":
        payment = f"Заказчик перечисляет аванс {advance} в течение 3 рабочих дней после получения счёта; порядок окончательного расчёта согласуется дополнительно."
    if case == "payment_date_distractor":
        payment = PAYMENTS[4].format(payment_date=payment_date)
    # Для цен из исходника, включая валюты и словесную запись, аванс задаём
    # процентом: не сравниваем независимые случайные суммы исходного набора.
    if "amount" in values or case == "amount_in_words":
        payment = payment.replace(advance, "10 % полной цены")
    if any(currency in amount for currency in ("EUR", "USD", "евро", "доллар")):
        payment = payment.replace("в рублях", "в валюте цены договора")
    acceptance = ACCEPTANCES[(index * 5 + index // 12) % len(ACCEPTANCES)].format(days=3 + index % 6)
    if case == "acceptance_period_distractor":
        acceptance = ACCEPTANCES[0].format(days=3 + index % 6)
    deadline = (
        f"до {finish:%d.%m.%Y}", f"не позднее {finish:%d.%m.%Y}",
        f"в течение {14 + index % 17} календарных дней с даты подписания договора",
        f"с {signed + timedelta(days=1):%d.%m.%Y} по {finish:%d.%m.%Y}",
        f"к {finish:%d.%m.%Y}",
    )[index % 5]
    if case == "relative_deadline":
        deadline = f"в течение {8 + index % 10} рабочих дней с даты получения исходных материалов"
    if case == "service_period":
        deadline = f"с {signed + timedelta(days=2):%d.%m.%Y} по {finish:%d.%m.%Y} включительно"
    f = Fragment()
    number = values.get("contract_number", f"П-{index + 1:03d}/26")
    f.paragraph([f"Договор оказания услуг № {number}. Дата подписания: {signed:%d.%m.%Y}."])
    if case == "no_target_entities":
        f.paragraph(["Приложение описывает состав рабочей документации: перечень файлов, правила их именования, требования к совместимости форматов и порядок хранения резервных копий."])
        f.paragraph([CONTEXTS[index % len(CONTEXTS)]])
        f.paragraph(["Координатор проекта Иван Петров ведёт журнал технических вопросов. Дата редакции приложения — 05.01.2026. Срок действия договора — до 31.12.2026. Обмен рабочими файлами осуществляется по адресу project@example.org."])
        f.paragraph(["Справочная цена лицензии третьего лица — 12 000 рублей. Лицензия приобретается по отдельной сделке и не включена в стоимость услуг по данному договору. Требования к версии программного обеспечения и формату архивов приведены в таблице совместимости."])
    else:
        parties = [(customer, "CUSTOMER", "Заказчик"), (contractor, "CONTRACTOR", "Исполнитель")]
        if index % 2 or case == "reversed_parties":
            parties.reverse()
        intro = []
        for name, label, role in parties:
            if case == "missing_" + FIELDS[label]:
                continue
            if intro:
                intro.append("; ")
            variant = index % 4
            if variant == 0:
                intro.extend([role + " — ", (name, label)])
            elif variant == 1:
                intro.extend([(name, label), f" (далее — {role})"])
            elif variant == 2:
                intro.extend([(name, label), f" (в дальнейшем — «{role}»)"])
            else:
                intro.extend([f"В роли {role.lower()} выступает ", (name, label)])
        intro.append(".")
        f.paragraph(intro)
        service = values.get("service", SERVICES[index % len(SERVICES)])
        f.paragraph([f"Предмет: оказание услуг по {service}. Отчётные материалы передаются в электронном виде в соответствии с приложением № 1; состав работ согласован в техническом задании."])
        clauses = []
        if case not in ("missing_amount", "advance_without_total"):
            clauses.append([("Полная стоимость услуг — ", "Общая цена за весь объём услуг составляет ",
                             "Итоговая стоимость оказания услуг: ", "Цена договора за все услуги — ")[index % 4],
                            (amount, "AMOUNT"), "; дополнительные обязательные платежи сверх указанной цены не предусмотрены."])
        else:
            f.paragraph(["Цена услуг определяется отдельной спецификацией, являющейся приложением к договору."])
        if case not in ("missing_deadline", "contract_validity_distractor"):
            clauses.append([("Срок оказания услуг — ", "Исполнитель завершает услуги ",
                             "Срок исполнения задания: ", "Все услуги должны быть оказаны ")[index % 4],
                            (deadline, "DEADLINE"), "."])
        else:
            f.paragraph(["График оказания услуг согласуется сторонами в отдельном приложении."])
        if case not in ("missing_payment_terms", "amount_without_payment_terms"):
            clauses.append([(payment, "PAYMENT_TERMS")])
        if case != "missing_acceptance_terms":
            clauses.append([(acceptance, "ACCEPTANCE_TERMS")])
        rng.shuffle(clauses)
        for clause_index, clause in enumerate(clauses, 1):
            f.paragraph([f"{clause_index}. "] + clause)
        f.paragraph([CONTEXTS[(index // 5) % len(CONTEXTS)]])
        f.paragraph([f"Срок действия договора — до 31.12.2026. Дата редакции технического задания — {signed:%d.%m.%Y}. Обмен уведомлениями осуществляется по адресам, указанным в реквизитах сторон."])
        if index % 3 == 0:
            f.paragraph(["Для согласования технических вопросов используется адрес project@example.org. Справочная стоимость лицензии стороннего поставщика — 12 000 рублей; лицензия не относится к цене услуг по этому договору."])
    return {"id": f"pilot-{index + 1:03d}", "schema_version": VERSION,
            "source_id": source["id"], "case": case, "text": f.text,
            "entities": f.entities}


def length_stats(lengths):
    ordered = sorted(lengths)
    return {"min": ordered[0], "mean": round(sum(lengths) / len(lengths), 2),
            "median": (ordered[(len(ordered) - 1) // 2] + ordered[len(ordered) // 2]) / 2,
            "max": ordered[-1]}


def write_json(path, value):
    with path.open("w", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "data")
    parser.add_argument("--overwrite", action="store_true", help="Перезаписать производные файлы после ручной проверки")
    args = parser.parse_args()
    source_path = args.source.resolve()
    output_dir = args.output_dir.resolve()
    paths = [output_dir / n for n in ("contracts_pilot_100.jsonl", "pilot.csv", "pilot_manifest.json", "pilot_stats.json", "example.json", "pilot_template.csv")]
    if source_path in paths:
        parser.error("Исходный файл не может быть одним из выходных файлов")
    if not args.overwrite and any(p.exists() for p in paths):
        parser.error("Производные файлы уже существуют; для осознанной перегенерации используйте --overwrite")
    raw = source_path.read_bytes()
    source = [json.loads(line) for line in raw.decode("utf-8-sig").splitlines() if line.strip()]
    if len(source) < 100 or len({r["id"] for r in source}) != len(source):
        parser.error("Нужно минимум 100 исходных записей с уникальными id")
    # Старый split не используем: пилот предназначен для проектирования схемы.
    selected = sorted(source, key=lambda r: hashlib.sha256(f"pilot-v1:{r['id']}".encode()).hexdigest())[:100]
    records = [make_record(row, i) for i, row in enumerate(selected)]
    output_dir.mkdir(parents=True, exist_ok=True)
    with paths[0].open("w", encoding="utf-8", newline="\n") as stream:
        for record in records:
            stream.write(json.dumps(record, ensure_ascii=False) + "\n")
    with paths[1].open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=["id", "text"] + list(FIELDS.values()), lineterminator="\n")
        writer.writeheader()
        for record in records:
            answers = {FIELDS[e["label"]]: e["text"] for e in record["entities"]}
            writer.writerow({"id": record["id"], "text": record["text"], **answers})
    write_json(paths[4], records[0])
    with paths[5].open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=["id", "text"] + list(FIELDS.values()), lineterminator="\n")
        writer.writeheader()
        answers = {FIELDS[e["label"]]: e["text"] for e in records[0]["entities"]}
        writer.writerow({"id": "demo-1", "text": records[0]["text"], **answers})
    write_json(paths[2], {
        "schema_version": VERSION, "purpose": "structure_pilot_not_final_test",
        "source_filename": source_path.name, "source_sha256": hashlib.sha256(raw).hexdigest(),
        "source_records": len(source), "output_records": len(records),
        "selection": "100 smallest SHA256('pilot-v1:' + str(source_id))",
        "generation_seed": 20261204, "case_counts": dict(Counter(r["case"] for r in records)),
        "source_ids": [r["source_id"] for r in records],
        "human_review": "pending", "source_modified": False,
    })
    from validate_pilot import validate
    stats = validate(paths[0], paths[1], paths[2])
    stats["source_text_length_chars"] = length_stats([len(r["text"]) for r in selected])
    write_json(paths[3], stats)
    if source_path.read_bytes() != raw:
        raise RuntimeError("Исходный файл изменился во время подготовки")
    print(json.dumps(stats, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
