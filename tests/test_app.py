import csv
import tempfile
import unittest
from datetime import date
from pathlib import Path

from main import (
    CSV_FIELDS,
    STATUSES,
    calculate_age,
    load_records,
    save_records,
    validate_form,
)


def valid_form(today):
    return {
        "patient": "Тестовый Пациент",
        "iin": "123456789012",
        "birth_date": "01.01.2000",
        "phone": "+7 (123) 456-78-90",
        "email": "patient@example.com",
        "specialty": "Терапевт",
        "doctor": "Иванова Анна Сергеевна",
        "date": today.strftime("%d.%m.%Y"),
        "time": "09:00",
        "visit_type": "Первичный",
        "format": "Очный",
    }


class FormValidationTests(unittest.TestCase):
    def test_accepts_valid_form_and_calculates_age_from_birth_date(self):
        today = date(2026, 11, 28)
        self.assertIsNone(validate_form(valid_form(today), "Кашель", today))
        self.assertEqual(calculate_age(date(2000, 1, 1), today), 26)

    def test_rejects_non_ascii_or_incomplete_iin(self):
        today = date(2026, 11, 28)
        form = valid_form(today)
        form["iin"] = "１２３４５６７８９０１２"
        self.assertIn("ИИН", validate_form(form, "", today))

    def test_rejects_non_padded_date_and_past_appointment(self):
        today = date(2026, 11, 28)
        form = valid_form(today)
        form["birth_date"] = "1.1.2000"
        self.assertIn("формате", validate_form(form, "", today))

        form = valid_form(today)
        form["date"] = "27.11.2026"
        self.assertIn("прошедшую", validate_form(form, "", today))

    def test_rejects_complaints_over_limit(self):
        today = date(2026, 11, 28)
        error = validate_form(valid_form(today), "x" * 301, today)
        self.assertIn("300", error)


class CsvPersistenceTests(unittest.TestCase):
    def test_round_trips_records_without_dropping_existing_entries(self):
        record = {field: "" for field in CSV_FIELDS}
        record.update(id="one", patient="Пациент", status=STATUSES[0])
        second = dict(record, id="two", patient="Другой пациент")

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "appointments.csv"
            save_records(path, [record])
            save_records(path, [record, second])
            self.assertEqual(load_records(path), [record, second])

    def test_rejects_duplicate_record_ids(self):
        record = {field: "" for field in CSV_FIELDS}
        record.update(id="same", patient="Пациент", status=STATUSES[0])

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "appointments.csv"
            with path.open("w", encoding="utf-8", newline="") as file:
                writer = csv.DictWriter(file, fieldnames=CSV_FIELDS)
                writer.writeheader()
                writer.writerow(record)
                writer.writerow(record)
            with self.assertRaisesRegex(ValueError, "повторяется"):
                load_records(path)


if __name__ == "__main__":
    unittest.main()
