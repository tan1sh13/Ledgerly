import pytest

from checker.data import load_reference_data
from checker.models import Invoice, LineItem
from checker.rules import run_all_checks


@pytest.fixture(scope="module")
def ref():
    return load_reference_data()


def make_invoice(**overrides):
    data = dict(
        invoice_number="SOS/2026/200",
        invoice_date="2026-12-05",
        vendor_name="Sharma Office Supplies",
        vendor_gstin="27AABCS1234F1Z5",
        po_number="PO-1001",
        bank_account="50100234567891",
        ifsc="HDFC0001234",
        line_items=[LineItem(sku="A4-500", description="A4 paper", quantity=10,
                             unit_price=260, amount=2600)],
        subtotal=2600,
        tax=468,
        total=3068,
    )
    data.update(overrides)
    return Invoice(**data)


def rules(invoice, ref):
    return {i.rule for i in run_all_checks(invoice, ref)}


def test_clean_invoice_passes(ref):
    assert rules(make_invoice(), ref) == set()


def test_wrong_total(ref):
    assert "total" in rules(make_invoice(total=3168), ref)


def test_line_maths(ref):
    bad = [LineItem(sku="A4-500", description="A4 paper", quantity=10, unit_price=260, amount=2800)]
    assert "line_amount" in rules(make_invoice(line_items=bad), ref)


def test_already_paid(ref):
    assert "duplicate" in rules(make_invoice(invoice_number="SOS/2026/118"), ref)


def test_bank_account_changed(ref):
    assert "bank_changed" in rules(make_invoice(bank_account="11112222333344"), ref)


def test_price_above_po(ref):
    items = [LineItem(sku="A4-500", description="A4 paper", quantity=10, unit_price=275, amount=2750)]
    found = rules(make_invoice(line_items=items, subtotal=2750, tax=495, total=3245), ref)
    assert "price_above_po" in found


def test_more_than_received(ref):
    items = [LineItem(sku="A4-500", description="A4 paper", quantity=60, unit_price=260, amount=15600)]
    found = rules(make_invoice(line_items=items, subtotal=15600, tax=2808, total=18408), ref)
    assert "qty_above_received" in found


def test_unknown_vendor(ref):
    found = rules(make_invoice(vendor_name="Random Traders", vendor_gstin=None), ref)
    assert "unknown_vendor" in found


def test_po_missing(ref):
    assert "po_not_found" in rules(make_invoice(po_number="PO-9999"), ref)


def test_item_not_on_po(ref):
    items = [LineItem(sku="STAPLER", description="Stapler", quantity=1, unit_price=2600, amount=2600)]
    assert "not_on_po" in rules(make_invoice(line_items=items), ref)


def test_batch_duplicate():
    from checker.rules import check_batch_duplicates
    found = check_batch_duplicates([make_invoice(), make_invoice(), make_invoice(invoice_number="X1")])
    assert list(found) == [1]
