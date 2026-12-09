import csv
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from validate_orders import FIELDS, ROOT, load_controls, validate


class ValidationTests(unittest.TestCase):
    def setUp(self):
        self.controls = load_controls(ROOT / "data/source_controls.json")
        with (ROOT / "data/orders_corrected.csv").open(newline="") as source:
            self.good_rows = list(csv.DictReader(source))

    def changed(self, rows):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "input.csv"
            with path.open("w", newline="") as target:
                writer = csv.DictWriter(target, fieldnames=FIELDS)
                writer.writeheader()
                writer.writerows(rows)
            return validate(path, self.controls)

    def test_dirty_sample(self):
        report, accepted = validate(ROOT / "data/orders_with_errors.csv", self.controls)
        self.assertFalse(report["ready_for_reporting"])
        self.assertEqual(report["checks"]["required_columns"], "PASS")
        self.assertEqual([e["record_number"] for e in report["exceptions"]], [1, 4, 5, 6, 7, 8, 9])
        self.assertEqual(len(accepted), 2)
        self.assertEqual(report["candidate_metrics"]["completed_amount_usd"], "250.00")
        self.assertEqual(report["input_records"], report["accepted_records"] + report["rejected_records"])

    def test_corrected_sample(self):
        report, accepted = self.changed(self.good_rows)
        self.assertTrue(report["ready_for_reporting"])
        self.assertEqual(report["candidate_metrics"], {
            "order_count": 8, "completed_count": 6, "completed_amount_usd": "555.50"})
        self.assertEqual(accepted[2]["status"], "completed")
        self.assertEqual(accepted[6]["amount_usd"], "-20.00")

    def test_missing_column_stops_downstream_checks(self):
        report, accepted = validate(ROOT / "data/orders_missing_column.csv", self.controls)
        self.assertEqual(report["checks"]["required_columns"], "FAIL")
        self.assertEqual(report["checks"]["reconciliation"], "NOT_RUN")
        self.assertEqual(accepted, [])

    def test_wrong_total_fails_only_reconciliation(self):
        self.good_rows[2]["amount_usd"] = "251.00"
        report, _ = self.changed(self.good_rows)
        self.assertEqual([k for k, v in report["checks"].items() if v == "FAIL"], ["reconciliation"])

    def test_missing_pending_order_caught_even_when_completed_total_matches(self):
        report, _ = self.changed([r for r in self.good_rows if r["status"] != "Pending"])
        self.assertFalse(report["ready_for_reporting"])
        self.assertTrue(report["reconciliation"][2]["matches"])
        self.assertFalse(report["reconciliation"][0]["matches"])

    def test_all_duplicate_occurrences_held_regardless_of_order(self):
        rows = self.good_rows + [dict(self.good_rows[0])]
        for records in (rows, list(reversed(rows))):
            report, accepted = self.changed(records)
            self.assertEqual(report["checks"]["duplicate_ids"], "FAIL")
            self.assertEqual(len(report["exceptions"]), 2)
            self.assertNotIn("1001", [r["order_id"] for r in accepted])

    def test_invalid_amounts_never_sneak_into_totals(self):
        for amount in ("NaN", "Infinity", "-Infinity", "12.345", "1e3", "abc", "0", "-1.00"):
            with self.subTest(amount=amount):
                self.good_rows[0]["amount_usd"] = amount
                report, _ = self.changed(self.good_rows)
                self.assertEqual(report["checks"]["business_rules"], "FAIL")
                self.assertFalse(report["ready_for_reporting"])

    def test_schema_ambiguity_and_empty_input(self):
        fixtures = ["", "order_id,order_id\n1001,1002\n",
                    ",".join(FIELDS) + "\n1001,2026-12-01\n",
                    ",".join(FIELDS) + '\n"unterminated']
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "bad.csv"
            for content in fixtures:
                with self.subTest(content=content):
                    path.write_text(content)
                    report, _ = validate(path, self.controls)
                    self.assertEqual(report["checks"]["required_columns"], "FAIL")
                    self.assertFalse(report["ready_for_reporting"])

    def test_required_fields_and_domain_rules(self):
        for field, value, check in (
            ("amount_usd", "   ", "missing_values"),
            ("order_id", "", "missing_values"),
            ("order_date", "2026-12-32", "business_rules"),
            ("order_date", "2026-11-30", "business_rules"),
            ("status", "Finished", "business_rules"),
            ("status", "Refunded", "business_rules"),
            ("currency", "EUR", "business_rules"),
        ):
            with self.subTest(field=field, value=value):
                rows = [dict(row) for row in self.good_rows]
                rows[0][field] = value
                report, _ = self.changed(rows)
                self.assertEqual(report["checks"][check], "FAIL")
                self.assertFalse(report["ready_for_reporting"])

    def test_bad_controls_return_input_error(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "controls.json"
            controls = dict(self.controls, expected_completed_amount_usd="NaN")
            path.write_text(json.dumps(controls))
            result = subprocess.run([sys.executable, str(ROOT / "validate_orders.py"),
                                     "--controls", str(path)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)
            self.assertIn("Could not run validation", result.stderr)

    def test_cli_outputs_are_isolated_and_gated(self):
        with tempfile.TemporaryDirectory() as directory:
            for filename, code in (("orders_corrected.csv", 0), ("orders_with_errors.csv", 1), ("orders_missing_column.csv", 1)):
                before = set(Path(directory).iterdir())
                result = subprocess.run([sys.executable, str(ROOT / "validate_orders.py"),
                                         "--input", str(ROOT / "data" / filename),
                                         "--output-dir", directory], capture_output=True, text=True)
                self.assertEqual(result.returncode, code, result.stderr)
                created = set(Path(directory).iterdir()) - before
                self.assertEqual(len(created), 1)
                output = created.pop()
                self.assertEqual((output / "validated_orders.csv").exists(), code == 0)
                json.loads((output / "validation_report.json").read_text())


if __name__ == "__main__":
    unittest.main()
