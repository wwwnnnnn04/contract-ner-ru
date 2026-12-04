"""Извлечение условий из фрагмента договора по правилам."""

import json
import re
import sys
from typing import Dict, Optional


_ORGANIZATION = (
    r'\b(?:ООО|АО|ПАО|ЗАО|ОАО|НКО|АНО|ГУП|МУП)\s*'
    r'(?:«[^»\n]+»|„[^“”\n]+[“”]|“[^”\n]+”|"[^"\n]+")'
)
_ASSIGNMENT = (
    rf"(?P<customer>{_ORGANIZATION})\s+поручает\s+(?P<contractor>{_ORGANIZATION})"
)

_MONEY = (
    r"(?:\d{1,3}(?:[ \u00a0\u202f]\d{3})+|\d+)(?:[.,]\d{1,2})?\s*"
    r"(?:рублей|рубля|рубль|руб\.|руб|₽|RUB)(?!\w)"
)
_AMOUNT = (
    r"\b(?:(?:полная|общая|итоговая)\s+стоимость(?:\s+(?:оказания\s+)?услуги?)?"
    r"|стоимость\s+(?:(?:оказания\s+)?услуги?|договора)|цена\s+(?:договора|услуги?))\b"
    r"\s*(?:(?:составляет|равна)\s+|[:—–-]\s*)?"
    rf"(?P<value>{_MONEY})"
)

_DATE = (
    r"(?:\d{1,2}\.\d{1,2}\.\d{4}|\d{1,2}\s+"
    r"(?:января|февраля|марта|апреля|мая|июня|июля|августа|"
    r"сентября|октября|ноября|декабря)(?:\s+\d{4}(?:\s+(?:года\b|г\.))?)?)(?!\w)"
)
_DURATION = (
    r"\d+\s+(?:(?:рабочих|рабочего|календарных|календарного|рабочий|календарный)\s+)?"
    r"(?:дней|дня|день|недель|недели|неделю|месяцев|месяца|месяц)\b"
)
_MARKED_TERM = rf"(?:(?:до|к|не\s+позднее)\s+{_DATE}|в\s+течение\s+{_DURATION})"
_DEADLINE_LABEL = (
    r"\bсрок\s+(?:(?:исполнения|выполнения)(?:\s+(?:услуги?|работ|договора))?"
    r"|оказания\s+услуги?)\b\s*(?:(?:составляет|установлен\s+на)\s+|[:—–-]\s*)?"
    rf"(?P<value>{_MARKED_TERM}|{_DATE}|{_DURATION})"
)
_SERVICE_ACTION = (
    rf"(?:поручает\s+{_ORGANIZATION}|оказать\s+услуг[иу]|выполнить\s+работы"
    r"|услуги\s+(?:должны\s+быть\s+)?(?:оказать|оказаны|оказываются)"
    r"|работы\s+(?:должны\s+быть\s+)?(?:выполнить|выполнены|выполняются))"
)
# Поиск срока останавливается на границе фразы или при переходе к оплате и подписанию.
_SERVICE_DETAILS = (
    r"(?:(?!\b(?:оплат\w*|аванс\w*|подпис\w*|плат[её]ж\w*|расч[её]т\w*)\b)"
    r"[^.!?;,\n])*?"
)
_DEADLINE_IN_ACTION = rf"\b{_SERVICE_ACTION}(?!\w){_SERVICE_DETAILS}\b(?P<value>{_MARKED_TERM})"


def _first_value(text: str, *patterns: str) -> Optional[str]:
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            return match.group("value")
    return None


def _find_party(text: str, role: str) -> Optional[str]:
    return _first_value(
        text,
        rf"\b{role}\s*(?:[:—–-]\s*)?(?P<value>{_ORGANIZATION})",
        rf'(?P<value>{_ORGANIZATION})\s*\(\s*[«"„“]?{role}[»"“”]?\s*\)',
        rf'(?P<value>{_ORGANIZATION}),?\s+именуем\w*\s+'
        rf'(?:в\s+дальнейшем\s+)?[«"„“]?{role}(?:ом)?\b',
    )


def extract_entities(text: str) -> Dict[str, Optional[str]]:
    """Возвращает точные подстроки или None для каждого из четырёх полей."""
    parties = re.search(_ASSIGNMENT, text, re.IGNORECASE)
    customer = _find_party(text, "заказчик")
    contractor = _find_party(text, "исполнитель")
    if parties:
        customer = customer or parties["customer"]
        contractor = contractor or parties["contractor"]
    return {
        "customer": customer,
        "contractor": contractor,
        "amount": _first_value(text, _AMOUNT),
        "deadline": _first_value(text, _DEADLINE_LABEL, _DEADLINE_IN_ACTION),
    }


def main() -> None:
    if len(sys.argv) == 1:
        print('Пример запуска: python3 baseline.py "Стоимость услуг составляет 4 800 рублей."')
        return
    print(json.dumps(extract_entities(sys.argv[1]), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
