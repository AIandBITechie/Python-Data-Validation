# Your Python script ran successfully. Can you trust the result?

A hands-on data validation exercise for BI beginners, prepared for **Data Analytics Hub · Mohith Reddy**.

Start with a CSV that looks believable but contains errors. Run five checks, read the exceptions, and compare the result with a corrected version. Everything runs locally using Python's standard library. No packages, account, paid service, or cloud connection are required.

**Sample project:** all orders, business rules and control totals are fictional teaching data.

## The business question

An analyst receives an order export for December 1–5, 2026. Before using it in a dashboard, the team needs to know: **How many completed orders do we have, and what is their total order value in USD?**

One row represents one order—not one order line. The reporting team has a separate order-system control report showing eight orders, including six completed orders worth **$555.50**. In this exercise that independent report is represented by `data/source_controls.json` and was manually authored. It is not calculated from the CSV being checked.

Completed order value is not recognized revenue, profit, or cash received. Pending and refunded orders are valid records, but they do not contribute to the completed-order metric.

## Get started in five minutes

1. Install a supported Python 3 release from [python.org](https://www.python.org/downloads/) if needed. The project uses features available in Python 3.9 or newer.
2. On this GitHub page, choose **Code → Download ZIP**, then extract it into a folder you can find. You can also clone the repository if you already use Git.
3. Open Terminal on macOS/Linux or PowerShell on Windows **inside the extracted project folder** (the folder containing `validate_orders.py`).
4. Check that Python is available:

   ```sh
   python3 --version
   ```

   On Windows, use `py -3 --version`. Replace `python3` with `py -3` in all commands below.

5. Run the intentionally flawed file:

   ```sh
   python3 validate_orders.py
   ```

You should see:

```text
required_columns: PASS
missing_values: FAIL
duplicate_ids: FAIL
business_rules: FAIL
reconciliation: FAIL
Records: 9 input / 2 accepted / 7 rejected
order_count: expected 8, actual 2
completed_count: expected 6, actual 1
completed_amount_usd: expected 555.50, actual 250.00
Result: FAIL — review exceptions; no validated CSV created
Reports: .../reports/run-...
```

**A FAIL is the expected outcome here.** The program ran correctly and found problems. It returns exit code `1` so an automated workflow can stop instead of publishing unreliable output.

## What each check does

| Check | What the script checks | Why it matters |
|---|---|---|
| 1. Required columns | All five expected column names, no duplicate or unexpected headers, and matching row widths | Avoids guessing which field a value belongs to |
| 2. Missing values | Every field is required; whitespace-only values count as blank | A missing amount cannot silently become zero |
| 3. Duplicate IDs | IDs are unique after trimming surrounding spaces | Prevents counting the same order twice |
| 4. Business rules | Four-digit IDs, real dates within the control period, allowed statuses, USD currency, and valid amounts/signs | Checks whether values make sense for this agreed use case |
| 5. Reconciliation | Accepted order count, completed count and completed amount against the separate controls | Detects missing records or incorrect totals that row-level checks can miss |

Headers are exact and case-sensitive; their order may vary. This exercise requires exactly `order_id`, `order_date`, `status`, `amount_usd`, `currency`.

The script trims surrounding whitespace and converts statuses to lowercase. It preserves original values in the exception report and never changes your input file. Statuses `completed`, `pending`, and `refunded` are allowed. Currency must be `USD`.

Amounts must use plain decimal notation, up to nine integer digits and two decimal places. Values such as `NaN`, `Infinity`, `1e3`, `$100`, `1,000.00`, and `12.345` are rejected. Completed and pending orders must be positive; refunded orders must be negative. These are **exercise rules**, not universal accounting rules. A refund stored as a positive amount in another source would need a different rule.

All occurrences of a duplicated ID are held for review. Keeping the first row automatically could preserve the wrong version.

## Read the reports

Each run creates a new `reports/run-...` folder, whose exact location is printed in the terminal. Open:

- `validation_report.json`: five check statuses, schema problems, expected versus actual totals, candidate metrics and the final reporting gate.
- `exceptions.json`: one entry per rejected record, with the original values and every reason it failed. A record may have more than one issue, but it is counted as rejected only once.
- `validated_orders.csv`: created **only when all five checks pass**. It contains all accepted orders, including pending/refunded orders, with normalized statuses and amounts.

Record numbers start at 1 immediately after the header. They are CSV record numbers, not necessarily physical line numbers if a quoted field contains line breaks.

In the flawed file, records 1 and 4 repeat ID `1001`; record 5 has a blank amount; record 6 has a blank ID; record 7 contains `NaN`; record 8 has an impossible date; and record 9 uses `Finished`. Records 2 and 3 pass the row-level checks.

The remaining $250.00 is a **candidate subtotal**, not a complete business result. Do not publish it while the reporting gate is false. The seven rejected records remain visible for investigation.

## Try the missing-column case

```sh
python3 validate_orders.py --input data/orders_missing_column.csv
```

The first check fails because `amount_usd` is absent. The remaining checks show `NOT_RUN`, and no validated CSV is created. Fixing the structure comes before trusting row-level checks. Malformed CSV, repeated headers and unequal row widths also stop downstream validation.

## Review the corrected file

The corrected fixture represents a new export after the fictional source owner confirmed these changes:

| Problem | Confirmed correction in the teaching fixture |
|---|---|
| Duplicate `1001` | Keep one confirmed order |
| Blank amount on `1004` | Source amount is $75.00 |
| Blank ID on the $40.00 order | Source ID is `1005` |
| `NaN` on `1006` | Source amount is $30.00 |
| Impossible date on `1007` | Source date is December 4, 2026 |
| `Finished` on `1008` | Source status is `Completed` |

The validator does not infer these corrections. Never guess missing values or change the controls just to obtain a PASS.

```sh
python3 validate_orders.py --input data/orders_corrected.csv
```

Expected result: **all five checks PASS**, eight accepted orders, zero rejected orders, six completed orders, and **$555.50** completed order value. The arithmetic is:

```text
100.50 + 250.00 + 75.00 + 40.00 + 30.00 + 60.00 = 555.50
```

The $50.00 pending order and −$20.00 refunded order are excluded from this specific metric. They still count toward the eight-order source control and remain in the validated CSV.

## See the workflow

```mermaid
flowchart TD
    A[Source CSV] --> B{Required columns and structure valid?}
    B -->|No| C[Record schema issue; stop downstream checks]
    B -->|Yes| D[Check missing values, duplicate IDs and business rules]
    D --> E[Preserve exceptions and calculate candidate metrics]
    F[Independent source controls] --> G[Reconcile counts and completed amount]
    E --> G
    G --> H{All five checks pass?}
    H -->|No| I[Review source issues; correct and rerun]
    H -->|Yes| J[Write validated CSV]
```

GitHub renders this diagram. In a plain text editor it appears as readable flowchart source.

## Three useful experiments

Work on a copy of `orders_corrected.csv` so you retain the answer key.

1. **Change $250.00 to $251.00.** All row-level checks pass, but reconciliation fails because the completed amount becomes $556.50.
2. **Remove the pending order.** The completed total is still $555.50, but the total order count falls to seven. Reconciliation catches the missing order.
3. **Duplicate an order and reverse the file order.** Both occurrences remain exceptions. Validation does not depend on which version happened to appear first.

Before trying your own data, agree on what one row represents, which fields are essential, whether refunds are signed, the reporting dates and currency, and a trustworthy source for control totals. Do not use these sample controls for real business records.

## Project contents

```text
python-data-validation/
├── README.md
├── validate_orders.py
├── data/
│   ├── orders_with_errors.csv
│   ├── orders_missing_column.csv
│   ├── orders_corrected.csv
│   └── source_controls.json
├── examples/                 # Actual output from the three supplied cases
└── tests/test_validation.py
```

To run the automated checks:

```sh
python3 -m unittest discover -s tests -v
```

The checks cover the flawed and corrected samples, schema failures, missing records, wrong totals, duplicate handling, numeric edge cases, and the rule that failed runs cannot create a validated CSV.

Exit codes: `0` = passed; `1` = data failed validation; `2` = input/control/output error prevented completion. If a file cannot be read or controls are invalid, correct the error and rerun. Each successful invocation that produces diagnostics uses a new output folder so older results are not overwritten.

## Boundaries and next steps

Passing these five checks builds confidence, but does not prove every record is correct. Two incorrect amounts could offset each other and still match a total. This small exercise does not compare every order with a source ledger, detect fraud, check freshness, or provide a production audit trail. It loads the CSV into memory, so it is intended for small learning files.

For a production workflow, add record-by-record source reconciliation, domain-specific rules, freshness checks, appropriate access controls and an agreed exception-handling process. Raw exceptions can contain sensitive information when using real data; the included samples contain no real customers.

Python references: [CSV reading and writing](https://docs.python.org/3/library/csv.html) and [Decimal arithmetic](https://docs.python.org/3/library/decimal.html). The script parses money directly from decimal strings rather than binary floating-point values.

Related community post: [Your Python script ran successfully. Can you trust the result?](https://www.linkedin.com/feed/update/urn:li:activity:7536453104586719233/)

Beginner newsletter: [Python for BI Beginners: Turn a CSV File into a Useful Summary](https://www.linkedin.com/pulse/python-bi-beginners-turn-csv-file-useful-summary-mohith-reddy-allmc/)
