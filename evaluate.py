"""Scores the PDF reader and the rules against samples/answer_key.csv.

    python evaluate.py
"""
from pathlib import Path

import pandas as pd

from checker.data import load_reference_data
from checker.extract import extract_from_pdf
from checker.rules import run_all_checks

SAMPLES = Path(__file__).parent / "samples"
TEXT_FIELDS = ["invoice_number", "invoice_date", "vendor_name", "po_number", "bank_account"]
NUM_FIELDS = ["subtotal", "tax", "total"]


def main():
    key = pd.read_csv(SAMPLES / "answer_key.csv", dtype=str)
    ref = load_reference_data()

    field_hits = {f: 0 for f in TEXT_FIELDS + NUM_FIELDS}
    rule_hits = 0

    for _, row in key.iterrows():
        path = SAMPLES / row["file"]
        invoice = extract_from_pdf(path)

        wrong = []
        for f in TEXT_FIELDS:
            if str(getattr(invoice, f) or "").strip().lower() == row[f].strip().lower():
                field_hits[f] += 1
            else:
                wrong.append(f"{f}={getattr(invoice, f)!r}")
        for f in NUM_FIELDS:
            if abs(float(getattr(invoice, f)) - float(row[f])) < 0.01:
                field_hits[f] += 1
            else:
                wrong.append(f"{f}={getattr(invoice, f)!r}")

        found = {i.rule for i in run_all_checks(invoice, ref)}
        expected = set() if row["expected_issues"] == "clean" else set(row["expected_issues"].split(";"))
        rules_ok = found == expected
        rule_hits += rules_ok

        status = "OK  " if rules_ok and not wrong else "MISS"
        print(f"{status} {row['file']}")
        if wrong:
            print("       wrong fields:", ", ".join(wrong))
        if not rules_ok:
            print(f"       expected {sorted(expected) or 'no issues'}, got {sorted(found) or 'no issues'}")

    n = len(key)
    print("\nField accuracy")
    for f, hits in field_hits.items():
        print(f"  {f:<15} {hits}/{n}")
    print(f"\nInvoices where the flags were exactly right: {rule_hits}/{n}")


if __name__ == "__main__":
    main()
