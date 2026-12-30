import io

import pytest

from checker.data import DataError, invoices_from_csv, load_reference_data
from checker.rules import run_all_checks
from pathlib import Path

SAMPLES = Path(__file__).resolve().parent.parent / "samples"


def csv_file(text):
    return io.StringIO(text.strip() + "\n")


def test_odd_column_names_are_understood():
    vendors = csv_file("""
Supplier Code,Supplier Name,GST No,A/C No,IFSC Code
S1,Acme Tools,,123456789012,HDFC0000001
""")
    pos = csv_file("""
PO No,Supplier Name,Item Code,Qty,Rate
PO-77,Acme Tools,HAMMER,10,300
""")
    receipts = csv_file("""
PO No,Item Code,Qty Received
PO-77,HAMMER,10
""")
    paid = csv_file("""
Supplier Code,Bill No,Invoice Total
S1,AC-1,1000
""")
    ref = load_reference_data(vendors=vendors, pos=pos, receipts=receipts, paid=paid)

    assert ref["pos"].loc[0, "vendor_id"] == "S1"   # looked up from the name
    assert ref["pos"].loc[0, "unit_price"] == 300

    invoice_csv = csv_file("""
Bill No,Supplier,PO No,A/C No,Item Code,Qty,Rate,GST,Total
AC-2,Acme Tools,PO-77,123456789012,HAMMER,10,320,576,3776
""")
    [inv] = invoices_from_csv(invoice_csv)
    rules = {i.rule for i in run_all_checks(inv, ref)}
    assert rules == {"price_above_po"}


def test_missing_column_gives_clear_error():
    vendors = csv_file("""
vendor_id,vendor_name
V1,Someone
""")
    with pytest.raises(DataError, match="bank_account"):
        load_reference_data(vendors=vendors)


def test_sample_batch_csv():
    invoices = invoices_from_csv(SAMPLES / "invoices_batch.csv")
    assert len(invoices) == 5
    assert invoices[0].total == 18172
    assert len(invoices[0].line_items) == 2
