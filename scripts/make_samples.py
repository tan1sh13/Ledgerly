"""Generates fake invoice PDFs to test the checker with.

Each one has a known problem planted in it (or none), and the expected
results go into samples/answer_key.csv so evaluate.py can score the extractor.
The same invoices are also written to samples/invoices_batch.csv, for testing
the CSV upload.

    python scripts/make_samples.py
"""
import csv
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

OUT = Path(__file__).resolve().parent.parent / "samples"

SAMPLES = [
    {
        "file": "01_sharma_clean.pdf",
        "vendor": "Sharma Office Supplies", "gstin": "27AABCS1234F1Z5",
        "address": "14 Lamington Road, Mumbai 400007",
        "number": "SOS/2026/131", "date": "2026-11-21", "po": "PO-1001",
        "account": "50100234567891", "ifsc": "HDFC0001234",
        "items": [("A4-500", "A4 copier paper (500 sheets)", 50, 260),
                  ("PEN-BL-10", "Blue ball pens (box of 10)", 20, 120)],
        "expected": "clean",
    },
    {
        "file": "02_bluepeak_short_delivery.pdf",
        "vendor": "Bluepeak Electronics Pvt Ltd", "gstin": "29AACCB5678K1Z2",
        "address": "88 Hosur Road, Bengaluru 560068",
        "number": "BP-7802", "date": "2026-11-25", "po": "PO-1002",
        "account": "912010045678123", "ifsc": "UTIB0000456",
        "items": [("MON-24", "24 inch LED monitor", 5, 11500),
                  ("KB-WL", "Wireless keyboard", 10, 1450)],
        "expected": "qty_above_received",
    },
    {
        "file": "03_greenleaf_price_and_bank.pdf",
        "vendor": "GreenLeaf Packaging", "gstin": "07AAGCG9012M1Z8",
        "address": "Plot 22, Okhla Phase II, New Delhi 110020",
        "number": "GLP-2290", "date": "2026-11-28", "po": "PO-1003",
        "account": "77889900112", "ifsc": "ICIC0007788",   # not what's on file
        "items": [("BOX-M", "Corrugated box - medium", 400, 21),   # PO says 18
                  ("TAPE-48", "Packing tape 48mm", 100, 45)],
        "expected": "price_above_po;bank_changed",
    },
    {
        "file": "04_sharma_duplicate.pdf",
        "vendor": "Sharma Office Supplies", "gstin": "27AABCS1234F1Z5",
        "address": "14 Lamington Road, Mumbai 400007",
        "number": "SOS/2026/118", "date": "2026-11-02", "po": "PO-1001",
        "account": "50100234567891", "ifsc": "HDFC0001234",
        "items": [("A4-500", "A4 copier paper (500 sheets)", 30, 260)],
        "expected": "duplicate",
    },
    {
        "file": "05_bluepeak_wrong_total.pdf",
        "vendor": "Bluepeak Electronics Pvt Ltd", "gstin": "29AACCB5678K1Z2",
        "address": "88 Hosur Road, Bengaluru 560068",
        "number": "BP-7815", "date": "2026-12-01", "po": "PO-1002",
        "account": "912010045678123", "ifsc": "UTIB0000456",
        "items": [("KB-WL", "Wireless keyboard", 4, 1450)],
        "total_override": 6944,   # should be 6844
        "expected": "total",
    },
]


def money(x):
    return f"{x:,.2f}"


def build(sample):
    styles = getSampleStyleSheet()
    subtotal = sum(q * p for _, _, q, p in sample["items"])
    tax = round(subtotal * 0.18, 2)
    total = sample.get("total_override", subtotal + tax)

    doc = SimpleDocTemplate(str(OUT / sample["file"]), pagesize=A4,
                            topMargin=40, leftMargin=50, rightMargin=50)
    story = [
        Paragraph(sample["vendor"], styles["Title"]),
        Paragraph(sample["address"], styles["Normal"]),
        Paragraph(f"GSTIN: {sample['gstin']}", styles["Normal"]),
        Spacer(1, 16),
        Paragraph("TAX INVOICE", styles["Heading2"]),
        Paragraph(f"Invoice No: {sample['number']}", styles["Normal"]),
        Paragraph(f"Invoice Date: {sample['date']}", styles["Normal"]),
        Paragraph(f"PO Number: {sample['po']}", styles["Normal"]),
        Spacer(1, 8),
        Paragraph("Bill To: Northwind Traders, 5th Floor, Baner, Pune 411045", styles["Normal"]),
        Spacer(1, 16),
    ]

    rows = [["SKU", "Description", "Qty", "Unit Price", "Amount"]]
    for sku, desc, qty, price in sample["items"]:
        rows.append([sku, desc, str(qty), money(price), money(qty * price)])

    table = Table(rows, colWidths=[70, 200, 40, 80, 90])
    table.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8eef4")),
        ("ALIGN", (2, 1), (-1, -1), "RIGHT"),
    ]))
    story += [table, Spacer(1, 12)]

    story += [
        Paragraph(f"Subtotal {money(subtotal)}", styles["Normal"]),
        Paragraph(f"GST (18%) {money(tax)}", styles["Normal"]),
        Paragraph(f"<b>Total Amount Due {money(total)}</b>", styles["Normal"]),
        Spacer(1, 20),
        Paragraph("<b>Bank details for payment</b>", styles["Normal"]),
        Paragraph(f"Account No: {sample['account']}", styles["Normal"]),
        Paragraph(f"IFSC: {sample['ifsc']}", styles["Normal"]),
        Spacer(1, 12),
        Paragraph("Payment due within 30 days. Thank you for your business.", styles["Italic"]),
    ]
    doc.build(story)
    return subtotal, tax, total


def main():
    OUT.mkdir(exist_ok=True)
    key_rows = []
    for s in SAMPLES:
        subtotal, tax, total = build(s)
        key_rows.append({
            "file": s["file"], "invoice_number": s["number"], "invoice_date": s["date"],
            "vendor_name": s["vendor"], "po_number": s["po"], "bank_account": s["account"],
            "subtotal": subtotal, "tax": tax, "total": total,
            "expected_issues": s["expected"],
        })
        print("wrote", s["file"])

    with open(OUT / "answer_key.csv", "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(key_rows[0]))
        writer.writeheader()
        writer.writerows(key_rows)
    print("wrote answer_key.csv")

    # same invoices as one CSV, one row per line item
    with open(OUT / "invoices_batch.csv", "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["Invoice No", "Invoice Date", "Vendor Name", "GSTIN", "PO Number",
                         "Bank Account", "IFSC", "SKU", "Description", "Qty", "Rate",
                         "Amount", "Tax", "Total"])
        for s, key in zip(SAMPLES, key_rows):
            for n, (sku, desc, qty, price) in enumerate(s["items"]):
                header = [s["number"], s["date"], s["vendor"], s["gstin"], s["po"],
                          s["account"], s["ifsc"]]
                money_cols = [key["tax"], key["total"]] if n == 0 else ["", ""]
                writer.writerow(header + [sku, desc, qty, price, qty * price] + money_cols)
    print("wrote invoices_batch.csv")


if __name__ == "__main__":
    main()
