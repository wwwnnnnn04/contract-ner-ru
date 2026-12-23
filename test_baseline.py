import unittest

from baseline import extract_entities


EMPTY_ENTITIES = {"customer": None, "contractor": None, "amount": None, "deadline": None}


class ExtractEntitiesTest(unittest.TestCase):
    def test_all_four_fields(self):
        text = (
            "Договор подписан 10 декабря. ООО „Лён“ поручает ООО „Маяк“ настроить "
            "оборудование до 25 декабря. Аванс — 800 рублей. Полная стоимость услуг "
            "составляет 4 800 рублей."
        )
        self.assertEqual(
            extract_entities(text),
            {
                "customer": "ООО „Лён“",
                "contractor": "ООО „Маяк“",
                "amount": "4 800 рублей",
                "deadline": "до 25 декабря",
            },
        )

    def test_contractor_before_customer(self):
        text = 'Исполнитель: АО  «Луч», заказчик — ООО "Роса".'
        self.assertEqual(
            extract_entities(text),
            {"customer": 'ООО "Роса"', "contractor": "АО  «Луч»", "amount": None, "deadline": None},
        )

    def test_advance_before_total(self):
        text = "Аванс — 750 рублей, полная стоимость услуг составляет 3\u00a0500,50 руб."
        self.assertEqual(extract_entities(text)["amount"], "3\u00a0500,50 руб.")

    def test_signing_and_payment_dates_are_not_service_deadlines(self):
        text = (
            "Подписано 10 марта. Оплата до 17 марта. "
            "Срок оказания услуг — до 25 марта 2026 года."
        )
        self.assertEqual(extract_entities(text)["deadline"], "до 25 марта 2026 года")

    def test_only_advance_and_payment_date(self):
        text = "Аванс составляет 800 рублей. Срок оплаты — до 18 мая."
        self.assertEqual(extract_entities(text), EMPTY_ENTITIES)

    def test_empty_text(self):
        self.assertEqual(extract_entities(""), EMPTY_ENTITIES)

    def test_roles_after_organization_names(self):
        text = "АО «Кедр» (Исполнитель), ООО «Река», именуемое в дальнейшем «Заказчиком»."
        result = extract_entities(text)
        self.assertEqual(result["customer"], "ООО «Река»")
        self.assertEqual(result["contractor"], "АО «Кедр»")

    def test_relative_service_deadline(self):
        text = "Исполнитель обязуется оказать услуги в течение 5 рабочих дней."
        self.assertEqual(extract_entities(text)["deadline"], "в течение 5 рабочих дней")

    def test_numeric_service_deadline(self):
        text = "Услуги должны быть оказаны к 25.12.2026."
        self.assertEqual(extract_entities(text)["deadline"], "к 25.12.2026")

    def test_payment_date_in_the_service_sentence(self):
        text = "Исполнитель обязуется оказать услуги и получить оплату до 19 мая."
        self.assertIsNone(extract_entities(text)["deadline"])


class ExtendedRulesTest(unittest.TestCase):
    def test_parties_with_explanatory_phrases(self):
        text = ('«Восход» (АО) (далее — Исполнитель), '
                'Общество с ограниченной ответственностью «Волна» (в дальнейшем — «Заказчик»).')
        result = extract_entities(text)
        self.assertEqual(result["contractor"], "«Восход» (АО)")
        self.assertEqual(result["customer"], "Общество с ограниченной ответственностью «Волна»")

    def test_roles_in_genitive(self):
        result = extract_entities("В роли исполнителя выступает АО «Бор», в роли заказчика выступает ООО «Мир».")
        self.assertEqual(result["customer"], "ООО «Мир»")
        self.assertEqual(result["contractor"], "АО «Бор»")

    def test_prices(self):
        for price in ("17 тыс. руб.", "EUR 17 200", "12 300 руб. 15 коп.",
                      "7 000 (семь тысяч) рублей 00 копеек", "1,5 млн рублей"):
            with self.subTest(price=price):
                text = f"Аванс 800 рублей. Общая цена за весь объем услуг составляет {price}."
                self.assertEqual(extract_entities(text)["amount"], price)

    def test_monthly_fee_is_not_total(self):
        text = "Стоимость услуг — 10 000 руб. в месяц. Цена договора за все услуги — 60 000 рублей."
        self.assertEqual(extract_entities(text)["amount"], "60 000 рублей")

    def test_tariff_with_kopecks(self):
        for text in ("Стоимость услуг — 10 000 руб. 15 коп. в месяц.",
                     "Ежемесячная стоимость услуг — 8 000 рублей."):
            with self.subTest(text=text):
                self.assertIsNone(extract_entities(text)["amount"])

    def test_prepayment_after_service_action(self):
        for text in ("Исполнитель должен оказать услуги и получить предоплату до 5 июня.",
                     "Услуги оказаны и оплачиваются до 15 мая."):
            with self.subTest(text=text):
                self.assertIsNone(extract_entities(text)["deadline"])

    def test_entire_period(self):
        period = "с 12.02.2027 по 16.03.2027 включительно"
        text = f"Оплата до 10 февраля. Период оказания услуг — {period}. Приёмка до 20 марта."
        self.assertEqual(extract_entities(text)["deadline"], period)

    def test_relative_term_includes_anchor(self):
        for term in ("в течение 9 рабочих дней с даты получения материалов",
                     "в течение 14 дней со дня подписания договора"):
            with self.subTest(term=term):
                text = f"Исполнитель завершает оказание услуг {term}. Оплата до 5 июня."
                self.assertEqual(extract_entities(text)["deadline"], term)

    def test_acceptance_and_payment_are_not_service_deadlines(self):
        text = "Исполнитель завершает работы и направляет акт для приёмки до 8 мая. Оплата до 9 мая."
        self.assertIsNone(extract_entities(text)["deadline"])


if __name__ == "__main__":
    unittest.main()
