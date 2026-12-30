"""Checks that run on an extracted invoice before it gets paid.

Every check takes the invoice plus the reference data and returns a list of
Issue objects. An empty list means the check passed.
"""
from .models import Invoice, Issue

# rounding on invoices is never perfect, so allow a rupee either way
TOLERANCE = 1.0


def _norm(text):
    return " ".join(str(text or "").lower().replace(".", "").split())


def find_vendor(invoice: Invoice, vendors):
    # GSTIN is the most reliable thing to match on, fall back to the name
    if invoice.vendor_gstin:
        hit = vendors[vendors["gstin"].str.upper() == invoice.vendor_gstin.strip().upper()]
        if len(hit):
            return hit.iloc[0]

    name = _norm(invoice.vendor_name)
    for _, row in vendors.iterrows():
        known = _norm(row["vendor_name"])
        if name == known or name in known or known in name:
            return row
    return None


def check_vendor(invoice, vendor):
    if vendor is None:
        return [Issue(rule="unknown_vendor", severity="high",
                      message=f"'{invoice.vendor_name}' is not in the vendor master.")]
    return []


def check_math(invoice):
    issues = []

    for item in invoice.line_items:
        expected = item.quantity * item.unit_price
        if abs(expected - item.amount) > TOLERANCE:
            issues.append(Issue(
                rule="line_amount", severity="medium",
                message=f"{item.sku}: {item.quantity:g} x {item.unit_price:,.2f} = "
                        f"{expected:,.2f}, but the line says {item.amount:,.2f}."))

    lines_total = sum(i.amount for i in invoice.line_items)
    if abs(lines_total - invoice.subtotal) > TOLERANCE:
        issues.append(Issue(
            rule="subtotal", severity="medium",
            message=f"Line items add up to {lines_total:,.2f} but the subtotal is {invoice.subtotal:,.2f}."))

    if abs(invoice.subtotal + invoice.tax - invoice.total) > TOLERANCE:
        issues.append(Issue(
            rule="total", severity="high",
            message=f"Subtotal {invoice.subtotal:,.2f} + tax {invoice.tax:,.2f} = "
                    f"{invoice.subtotal + invoice.tax:,.2f}, but the invoice total is {invoice.total:,.2f}."))
    return issues


def check_duplicate(invoice, vendor, paid):
    if vendor is None:
        return []

    history = paid[paid["vendor_id"] == vendor["vendor_id"]]
    inv_no = _norm(invoice.invoice_number)

    same_number = history[history["invoice_number"].map(_norm) == inv_no]
    if len(same_number):
        row = same_number.iloc[0]
        when = f" on {row['paid_on']}" if row["paid_on"] else ""
        return [Issue(rule="duplicate", severity="high",
                      message=f"Invoice {invoice.invoice_number} from this vendor was already paid{when}.")]

    # different number but same amount and date is still suspicious
    if invoice.invoice_date:
        lookalike = history[(abs(history["total"] - invoice.total) <= TOLERANCE)
                            & (history["invoice_date"] == invoice.invoice_date)]
        if len(lookalike):
            row = lookalike.iloc[0]
            return [Issue(rule="possible_duplicate", severity="medium",
                          message=f"Same amount and date as invoice {row['invoice_number']}, "
                                  f"which has already been paid.")]
    return []


def check_bank_details(invoice, vendor):
    if vendor is None or not invoice.bank_account:
        return []

    issues = []
    acct = invoice.bank_account.replace(" ", "")
    if acct != str(vendor["bank_account"]):
        issues.append(Issue(
            rule="bank_changed", severity="high",
            message=f"Bank account on the invoice (ending {acct[-4:]}) doesn't match the one on file "
                    f"(ending {str(vendor['bank_account'])[-4:]}). Confirm with the vendor by phone "
                    f"before paying."))
    elif invoice.ifsc and invoice.ifsc.strip().upper() != str(vendor["ifsc"]).upper():
        issues.append(Issue(
            rule="bank_changed", severity="high",
            message=f"IFSC on the invoice ({invoice.ifsc}) doesn't match the one on file ({vendor['ifsc']})."))
    return issues


def check_against_po(invoice, vendor, pos, receipts):
    """The three-way match: invoice vs purchase order vs goods received."""
    if not invoice.po_number:
        return [Issue(rule="no_po", severity="medium", message="Invoice doesn't mention a PO number.")]

    po_lines = pos[pos["po_number"].str.upper() == invoice.po_number.strip().upper()]
    if po_lines.empty:
        return [Issue(rule="po_not_found", severity="high",
                      message=f"PO {invoice.po_number} doesn't exist.")]

    issues = []
    if vendor is not None and po_lines.iloc[0]["vendor_id"] != vendor["vendor_id"]:
        issues.append(Issue(rule="po_vendor", severity="high",
                            message=f"PO {invoice.po_number} was raised for a different vendor."))

    po_receipts = receipts[receipts["po_number"] == po_lines.iloc[0]["po_number"]]

    for item in invoice.line_items:
        po_line = po_lines[po_lines["sku"].str.upper() == item.sku.strip().upper()]
        if po_line.empty:
            issues.append(Issue(rule="not_on_po", severity="high",
                                message=f"{item.sku} ({item.description}) is not on the PO."))
            continue
        po_line = po_line.iloc[0]

        if item.unit_price > po_line["unit_price"] + 0.01:
            issues.append(Issue(
                rule="price_above_po", severity="high",
                message=f"{item.sku}: billed at {item.unit_price:,.2f} per unit, "
                        f"PO price is {po_line['unit_price']:,.2f}."))

        if item.quantity > po_line["quantity"]:
            issues.append(Issue(
                rule="qty_above_po", severity="medium",
                message=f"{item.sku}: billed {item.quantity:g}, PO was for {po_line['quantity']:g}."))

        received = po_receipts[po_receipts["sku"] == po_line["sku"]]["quantity_received"].sum()
        if item.quantity > received:
            issues.append(Issue(
                rule="qty_above_received", severity="high",
                message=f"{item.sku}: billed {item.quantity:g} but only {received:g} received."))
    return issues


def run_all_checks(invoice: Invoice, ref: dict) -> list[Issue]:
    vendor = find_vendor(invoice, ref["vendors"])

    issues = []
    issues += check_vendor(invoice, vendor)
    issues += check_math(invoice)
    issues += check_duplicate(invoice, vendor, ref["paid"])
    issues += check_bank_details(invoice, vendor)
    issues += check_against_po(invoice, vendor, ref["pos"], ref["receipts"])
    return issues


def check_batch_duplicates(invoices: list[Invoice]) -> dict[int, list[Issue]]:
    """Catches the same invoice showing up twice in one upload."""
    seen, found = {}, {}
    for idx, inv in enumerate(invoices):
        key = (_norm(inv.vendor_name), _norm(inv.invoice_number))
        if key in seen:
            found.setdefault(idx, []).append(Issue(
                rule="duplicate_in_batch", severity="high",
                message=f"Invoice {inv.invoice_number} appears more than once in this upload."))
        else:
            seen[key] = idx
    return found
