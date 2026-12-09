#!/usr/bin/env python3
"""Five understandable data checks. Standard library only; no network calls."""
import argparse
from collections import Counter
import csv
from datetime import date
from decimal import Decimal
import json
from pathlib import Path
import re
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
FIELDS = ["order_id", "order_date", "status", "amount_usd", "currency"]
CHECKS = ["required_columns", "missing_values", "duplicate_ids",
          "business_rules", "reconciliation"]
MONEY = re.compile(r"-?\d{1,9}(?:\.\d{1,2})?\Z")


def load_controls(path):
    """Controls must come from an independent source, never the file under test."""
    controls = json.loads(Path(path).read_text(encoding="utf-8"))
    start = date.fromisoformat(controls["period_start"])
    end = date.fromisoformat(controls["period_end"])
    if start > end or controls["currency"] != "USD":
        raise ValueError("Controls require an ordered date range and USD currency")
    for key in ("expected_order_count", "expected_completed_count"):
        if type(controls[key]) is not int or controls[key] < 0:
            raise ValueError(key + " must be a nonnegative integer")
    if controls["expected_completed_count"] > controls["expected_order_count"]:
        raise ValueError("Completed count cannot exceed order count")
    amount = controls["expected_completed_amount_usd"]
    if not isinstance(amount, str) or not MONEY.fullmatch(amount) or Decimal(amount) < 0:
        raise ValueError("Expected completed amount must be a nonnegative decimal string")
    return controls


def validate(input_path, controls):
    """Return diagnostics and normalized rows; do not mutate the input file."""
    report = {
        "input_file": Path(input_path).name,
        "checks": {name: "NOT_RUN" for name in CHECKS},
        "ready_for_reporting": False,
        "schema_errors": [], "exceptions": [], "controls": controls,
    }
    # csv.reader lets us detect unequal row widths before mapping fields.
    with Path(input_path).open(encoding="utf-8-sig", newline="") as source:
        reader = csv.reader(source, strict=True)
        try:
            header = next(reader, [])
            records = [(number, row) for number, row in enumerate(reader, start=1)]
        except csv.Error as exc:
            report["schema_errors"].append("Malformed CSV: " + str(exc))
            report["checks"]["required_columns"] = "FAIL"
            return report, []
    missing = sorted(set(FIELDS) - set(header))
    repeated = sorted(name for name, count in Counter(header).items() if count > 1)
    extra = sorted(set(header) - set(FIELDS))
    if missing:
        report["schema_errors"].append("Missing required columns: " + ", ".join(missing))
    if repeated:
        report["schema_errors"].append("Repeated column names: " + ", ".join(repeated))
    if extra:
        report["schema_errors"].append("Unexpected columns: " + ", ".join(extra))
    for number, row in records:
        if len(row) != len(header):
            report["schema_errors"].append(
                "Record {} has {} fields; header has {}".format(number, len(row), len(header)))
    report["input_records"] = len(records)
    if report["schema_errors"]:
        report["checks"]["required_columns"] = "FAIL"
        return report, []  # Column ambiguity makes downstream checks unsafe.
    report["checks"].update({name: "PASS" for name in CHECKS})
    rows = [(number, dict(zip(header, row))) for number, row in records]
    # In this exercise one row represents ONE order. IDs are case-sensitive.
    ids = Counter(raw["order_id"].strip() for _, raw in rows if raw["order_id"].strip())
    accepted = []
    for number, raw in rows:
        row = {key: value.strip() for key, value in raw.items()}
        row["status"] = row["status"].lower()
        reasons = []

        def flag(check, field, message):
            report["checks"][check] = "FAIL"
            reasons.append({"check": check, "field": field, "message": message})

        for field in FIELDS:
            if not row[field]:
                flag("missing_values", field, "Required value is blank")
        if row["order_id"] and ids[row["order_id"]] > 1:
            flag("duplicate_ids", "order_id", "Repeated ID: review every occurrence; do not keep an arbitrary row")
        if row["order_id"] and not re.fullmatch(r"[0-9]{4}", row["order_id"]):
            flag("business_rules", "order_id", "Expected a four-digit order ID")
        if row["status"] and row["status"] not in {"completed", "pending", "refunded"}:
            flag("business_rules", "status", "Allowed: completed, pending, refunded")
        if row["currency"] and row["currency"] != controls["currency"]:
            flag("business_rules", "currency", "Expected USD; no currency conversion is performed")
        if row["order_date"]:
            try:
                if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", row["order_date"]):
                    raise ValueError("format")
                order_date = date.fromisoformat(row["order_date"])
                if not date.fromisoformat(controls["period_start"]) <= order_date <= date.fromisoformat(controls["period_end"]):
                    raise ValueError("period")
            except ValueError:
                flag("business_rules", "order_date", "Expected a real YYYY-MM-DD date within the control period")
        amount = None
        if row["amount_usd"]:
            # Strict syntax also excludes NaN, Infinity, exponent notation and commas.
            # No rounding or replacing invalid amounts with zero.
            if not MONEY.fullmatch(row["amount_usd"]):
                flag("business_rules", "amount_usd", "Expected a finite amount with up to 9 integer digits and 2 decimals")
            else:
                amount = Decimal(row["amount_usd"])
                if row["status"] in {"completed", "pending"} and amount <= 0:
                    flag("business_rules", "amount_usd", "Completed and pending orders must have a positive amount")
                if row["status"] == "refunded" and amount >= 0:
                    flag("business_rules", "amount_usd", "Refunded orders must have a negative amount in this exercise")
        if reasons:
            report["exceptions"].append({"record_number": number, "raw": raw, "reasons": reasons})
        else:
            row["amount_usd"] = format(amount, ".2f")
            accepted.append(row)

    completed = [row for row in accepted if row["status"] == "completed"]
    actual = {
        "order_count": len(accepted),
        "completed_count": len(completed),
        "completed_amount_usd": format(sum((Decimal(row["amount_usd"]) for row in completed), Decimal("0.00")), ".2f"),
    }
    comparisons = []
    for key, value in actual.items():
        expected = controls["expected_" + key]
        matches = Decimal(value) == Decimal(expected) if key.endswith("usd") else value == expected
        comparisons.append({"metric": key, "expected": expected, "actual": value, "matches": matches})
    report["reconciliation"] = comparisons
    report["checks"]["reconciliation"] = "PASS" if all(item["matches"] for item in comparisons) else "FAIL"
    report["accepted_records"] = len(accepted)
    report["rejected_records"] = len(report["exceptions"])
    report["candidate_metrics"] = actual
    report["ready_for_reporting"] = all(status == "PASS" for status in report["checks"].values())
    return report, accepted


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=ROOT / "data/orders_with_errors.csv")
    parser.add_argument("--controls", type=Path, default=ROOT / "data/source_controls.json")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "reports")
    args = parser.parse_args()
    try:
        controls = load_controls(args.controls)
        report, accepted = validate(args.input, controls)
        args.output_dir.mkdir(parents=True, exist_ok=True)
        # Every run gets its own folder: an old successful output cannot masquerade
        # as a newly validated result after a failed run.
        output = Path(tempfile.mkdtemp(prefix="run-", dir=args.output_dir))
        (output / "validation_report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        (output / "exceptions.json").write_text(json.dumps(report["exceptions"], indent=2) + "\n", encoding="utf-8")
        if report["ready_for_reporting"]:
            with (output / "validated_orders.csv").open("w", encoding="utf-8", newline="") as target:
                writer = csv.DictWriter(target, fieldnames=FIELDS)
                writer.writeheader()
                writer.writerows(accepted)
    except (OSError, UnicodeError, ValueError, KeyError, TypeError) as exc:
        print("Could not run validation: {}".format(exc), file=sys.stderr)
        return 2
    for check, status in report["checks"].items():
        print("{}: {}".format(check, status))
    for error in report["schema_errors"]:
        print("  " + error)
    if "accepted_records" in report:
        print("Records: {} input / {} accepted / {} rejected".format(
            report["input_records"], report["accepted_records"], report["rejected_records"]))
    for item in report.get("reconciliation", []):
        print("{}: expected {}, actual {}".format(item["metric"], item["expected"], item["actual"]))
    print("Result: " + ("PASS — validated CSV created" if report["ready_for_reporting"] else "FAIL — review exceptions; no validated CSV created"))
    print("Reports: " + str(output.resolve()))
    return 0 if report["ready_for_reporting"] else 1


if __name__ == "__main__":
    sys.exit(main())
