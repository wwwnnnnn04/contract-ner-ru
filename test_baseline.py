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


if __name__ == "__main__":
    unittest.main()
