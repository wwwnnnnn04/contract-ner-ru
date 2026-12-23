"""Извлечение условий из фрагмента договора по правилам."""

import json
import re
import sys
from typing import Dict, Optional, Tuple

Span = Tuple[int, int]


_FORM = (
    r"(?:ООО|АО|ПАО|ЗАО|ОАО|НКО|АНО|ГУП|МУП|ИП"
    r"|общество с ограниченной ответственностью|(?:публичное )?акционерное общество)"
)
_QUOTED = r'(?:«[^»\n]+»|„[^“”\n]+[“”]|“[^”\n]+”|"[^"\n]+")'
_ORGANIZATION = rf"(?:\b{_FORM}\s*{_QUOTED}|{_QUOTED}\s*\({_FORM}\))"
_ASSIGNMENT = (
    rf"(?P<customer>{_ORGANIZATION})\s+поручает\s+(?P<contractor>{_ORGANIZATION})"
)

_NUMBER = r"(?:\d{1,3}(?:[ \u00a0\u202f]\d{3})+|\d+)(?:[.,]\d{1,2})?"
_MONEY = (
    rf"(?:(?:EUR|USD|RUB)\s+{_NUMBER}(?![ \u00a0\u202f]\d|[.,]\d)|{_NUMBER}"
    r"(?:\s+(?:тыс\.?|млн|млрд))?"
    r"(?:\s*\((?:сумма\s+прописью:\s*)?[а-яё -]{1,160}\))?"
    r"\s*(?:российских\s+)?(?:рублей|рубля|рубль|руб\.|руб(?!\.)|₽|RUB|EUR|USD|евро)"
    r"(?:\s+\d{1,2}\s+(?:коп\.|копеек|копейки|копейка))?)(?!\w)"
)
_AMOUNT = (
    r"\b(?:(?:полная|общая|итоговая)\s+стоимость(?:\s+(?:оказания\s+)?услуги?)?"
    r"|стоимость\s+(?:(?:оказания\s+)?услуги?|договора)"
    r"|цена\s+(?:договора|услуги?|за\s+весь\s+объ[её]м\s+услуг))\b"
    r"(?:\s+за\s+все\s+услуги)?"
    r"\s*(?:(?:составляет|равна)\s+|[:—–-]\s*)?"
    rf"(?P<value>{_MONEY})"
)
_RATE = r"\s*(?:/\s*|(?:в|за)\s+)(?:час|день|сутки|месяц|год)\b"

_DATE = (
    r"(?:\d{1,2}\.\d{1,2}\.\d{4}|\d{1,2}\s+"
    r"(?:января|февраля|марта|апреля|мая|июня|июля|августа|"
    r"сентября|октября|ноября|декабря)(?:\s+\d{4}(?:\s+(?:года\b|г\.))?)?)(?!\w)"
)
_DURATION = (
    r"\d+\s+(?:(?:рабочих|рабочего|календарных|календарного|рабочий|календарный)\s+)?"
    r"(?:дней|дня|день|недель|недели|неделю|месяцев|месяца|месяц)\b"
)
# Срок может зависеть от события. Ограничиваем список событий, чтобы не
# захватывать следующие условия оплаты или приёмки.
_ANCHOR = (
    r"(?:с\s+(?:даты|момента)|со\s+дня|после)\s+"
    r"(?:подписания\s+(?:настоящего\s+)?договора|получения\s+(?:исходных\s+)?материалов"
    r"|получения\s+заявки|внесения\s+аванса)"
)
_RELATIVE = rf"{_DURATION}(?:\s+{_ANCHOR})?"
_PERIOD = rf"с\s+{_DATE}\s+по\s+{_DATE}(?:\s+включительно)?"
_MARKED_TERM = rf"(?:{_PERIOD}|(?:до|к|не\s+позднее)\s+{_DATE}|в\s+течение\s+{_RELATIVE})"
_DEADLINE_LABEL = (
    r"\b(?:срок|период)\s+(?:(?:исполнения|выполнения)(?:\s+(?:услуги?|работ|задания|договора))?"
    r"|оказания\s+услуги?)\b\s*(?:(?:составляет|установлен\s+на)\s+|[:—–-]\s*)?"
    rf"(?P<value>{_MARKED_TERM}|{_DATE}|{_RELATIVE})"
)
_SERVICE_ACTION = (
    rf"(?:поручает\s+{_ORGANIZATION}|оказать\s+услуг[иу]|выполнить\s+работы"
    r"|заверш(?:ает|ить)\s+(?:оказание\s+услуг|услуги|работы)"
    r"|услуги\s+(?:должны\s+быть\s+)?(?:оказать|оказаны|оказываются)"
    r"|работы\s+(?:должны\s+быть\s+)?(?:выполнить|выполнены|выполняются))"
)
# Поиск срока останавливается на границе фразы или при переходе к оплате и подписанию.
_SERVICE_DETAILS = (
    r"(?:(?!\b(?:(?:пред)?опла[тч]\w*|при[её]мк\w*|аванс\w*|подпис\w*|плат[её]ж\w*|расч[её]т\w*)\b)"
    r"[^.!?;,\n])*?"
)
_DEADLINE_IN_ACTION = rf"\b{_SERVICE_ACTION}(?!\w){_SERVICE_DETAILS}\b(?P<value>{_MARKED_TERM})"


def _first_span(text: str, *patterns: str) -> Optional[Span]:
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            return match.span("value")
    return None


def _find_amount(text: str) -> Optional[Span]:
    # Проверяем тариф после захвата всей суммы, включая копейки.
    for match in re.finditer(_AMOUNT, text, re.IGNORECASE):
        if re.match(_RATE, text[match.end():], re.IGNORECASE):
            continue
        if re.search(r"\b(?:ежемесячная|почасовая|годовая)\s+$", text[:match.start()], re.IGNORECASE):
            continue
        return match.span("value")
    return None


def _find_party(text: str, role: str, genitive: str) -> Optional[Span]:
    return _first_span(
        text,
        rf"\b{role}\s*(?:[:—–-]\s*)?(?P<value>{_ORGANIZATION})",
        rf"\bв\s+роли\s+(?:{genitive}|{role})\s+выступает\s+(?P<value>{_ORGANIZATION})",
        rf'(?P<value>{_ORGANIZATION})\s*\(\s*'
        rf'(?:(?:далее|в\s+дальнейшем)\s*[:—–-]?\s*)?[«"„“]?{role}[»"“”]?\s*\)',
        rf'(?P<value>{_ORGANIZATION}),?\s+именуем\w*\s+'
        rf'(?:в\s+дальнейшем\s+)?[«"„“]?{role}(?:ом)?\b',
    )


def extract_spans(text: str) -> Dict[str, Optional[Span]]:
    """Границы [start, end) берём из совпадения, даже если подстрока повторяется."""
    parties = re.search(_ASSIGNMENT, text, re.IGNORECASE)
    customer = _find_party(text, "заказчик", "заказчика")
    contractor = _find_party(text, "исполнитель", "исполнителя")
    if parties:
        customer = customer or parties.span("customer")
        contractor = contractor or parties.span("contractor")
    return {
        "customer": customer,
        "contractor": contractor,
        "amount": _find_amount(text),
        "deadline": _first_span(text, _DEADLINE_LABEL, _DEADLINE_IN_ACTION),
    }


def extract_entities(text: str) -> Dict[str, Optional[str]]:
    """Возвращает точные подстроки или None для каждого из четырёх полей."""
    return {
        field: text[span[0]:span[1]] if span is not None else None
        for field, span in extract_spans(text).items()
    }


def main() -> None:
    if len(sys.argv) == 1:
        print('Пример запуска: python3 baseline.py "Стоимость услуг составляет 4 800 рублей."')
        return
    print(json.dumps(extract_entities(sys.argv[1]), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
