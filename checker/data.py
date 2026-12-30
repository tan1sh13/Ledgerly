"""Loading and cleaning the CSV files the checker works with.

Column names don't have to match exactly. "PO No", "po_number" and
"Purchase Order" all end up as po_number, so most exports from Tally,
Zoho, Excel etc. can be dropped in with little or no editing.
"""
import re
from pathlib import Path

import pandas as pd

from .models import Invoice, LineItem

DATA_DIR = Path(__file__).resolve().parent.parent / "data"

ALIASES = {
    "vendor_id": ["vendor_id", "vendor_code", "supplier_id", "supplier_code", "party_code"],
    "vendor_name": ["vendor_name", "vendor", "supplier", "supplier_name", "party", "party_name"],
    "gstin": ["gstin", "gst_no", "gst_number", "vendor_gstin", "gstin_uin"],
    "bank_account": ["bank_account", "account_no", "account_number", "bank_account_no", "ac_no", "a_c_no"],
    "ifsc": ["ifsc", "ifsc_code"],
    "po_number": ["po_number", "po_no", "po", "purchase_order", "purchase_order_no", "order_no"],
    "sku": ["sku", "item_code", "product_code", "item", "part_no", "code"],
    "description": ["description", "item_description", "item_name", "product", "particulars"],
    "quantity": ["quantity", "qty", "ordered_qty", "qty_ordered", "units", "billed_qty"],
    "unit_price": ["unit_price", "rate", "price", "unit_rate", "price_per_unit"],
    "amount": ["amount", "line_total", "line_amount", "value"],
    "quantity_received": ["quantity_received", "qty_received", "received_qty", "received", "grn_qty"],
    "grn_number": ["grn_number", "grn_no", "grn", "receipt_no"],
    "received_date": ["received_date", "grn_date", "receipt_date"],
    "invoice_number": ["invoice_number", "invoice_no", "bill_no", "bill_number", "invoice"],
    "invoice_date": ["invoice_date", "bill_date", "date"],
    "vendor_gstin": ["vendor_gstin"],
    "subtotal": ["subtotal", "sub_total", "taxable_value", "taxable_amount"],
    "tax": ["tax", "gst", "gst_amount", "tax_amount", "total_tax"],
    "total": ["total", "invoice_total", "grand_total", "total_amount", "amount_due"],
    "paid_on": ["paid_on", "payment_date", "paid_date"],
}

REQUIRED = {
    "vendors": ["vendor_id", "vendor_name", "bank_account"],
    "pos": ["po_number", "vendor_id", "sku", "quantity", "unit_price"],
    "receipts": ["po_number", "sku", "quantity_received"],
    "paid": ["vendor_id", "invoice_number", "total"],
    "invoices": ["invoice_number", "vendor_name", "sku", "quantity", "unit_price"],
}

# filled with blanks when a file doesn't have them, so the rules can rely on them
OPTIONAL = {
    "vendors": ["gstin", "ifsc"],
    "pos": ["description"],
    "paid": ["invoice_date", "paid_on"],
}

NUMERIC = ["quantity", "unit_price", "amount", "quantity_received", "subtotal", "tax", "total"]

FRIENDLY = {
    "vendors": "Vendor master",
    "pos": "Purchase orders",
    "receipts": "Goods receipts",
    "paid": "Paid invoices",
    "invoices": "Invoices",
}


class DataError(ValueError):
    pass


def _snake(col):
    return re.sub(r"[^a-z0-9]+", "_", str(col).strip().lower()).strip("_")


def standardise_columns(df, kind):
    lookup = {alias: field for field, names in ALIASES.items() for alias in names}
    # vendor_gstin is only a separate thing on invoices
    if kind != "invoices":
        lookup["vendor_gstin"] = "gstin"

    renamed, seen = {}, set()
    for col in df.columns:
        field = lookup.get(_snake(col), _snake(col))
        if field in seen:
            continue  # keep the first matching column
        renamed[col] = field
        seen.add(field)

    df = df[list(renamed)].rename(columns=renamed)
    return df


def _to_number(series):
    cleaned = series.astype(str).str.replace(r"[^\d.\-]", "", regex=True)
    return pd.to_numeric(cleaned, errors="coerce")


def clean(df, kind, vendors=None):
    df = standardise_columns(df, kind)
    df = df.dropna(how="all")

    # a lot of exports have vendor names instead of codes, so translate them
    if "vendor_id" in REQUIRED[kind] and "vendor_id" not in df.columns \
            and "vendor_name" in df.columns and vendors is not None:
        by_name = dict(zip(vendors["vendor_name"].str.lower().str.strip(), vendors["vendor_id"]))
        df["vendor_id"] = df["vendor_name"].str.lower().str.strip().map(by_name)

    missing = [c for c in REQUIRED[kind] if c not in df.columns]
    if missing:
        raise DataError(f"{FRIENDLY[kind]}: missing column(s) {', '.join(missing)}. "
                        f"Found: {', '.join(df.columns)}")

    for col in df.columns:
        if col in NUMERIC:
            df[col] = _to_number(df[col])
        else:
            df[col] = df[col].fillna("").astype(str).str.strip()
            # Excel likes to turn 50100234567891 into 50100234567891.0
            df[col] = df[col].str.replace(r"^(\d+)\.0$", r"\1", regex=True)

    for col in OPTIONAL.get(kind, []):
        if col not in df.columns:
            df[col] = ""
    return df.reset_index(drop=True)


def read_csv(source):
    """source can be a path or an uploaded file object."""
    if hasattr(source, "seek"):
        source.seek(0)
    try:
        return pd.read_csv(source, dtype=str, skipinitialspace=True)
    except UnicodeDecodeError:
        source.seek(0) if hasattr(source, "seek") else None
        return pd.read_csv(source, dtype=str, encoding="latin-1", skipinitialspace=True)


def load_reference_data(vendors=None, pos=None, receipts=None, paid=None, data_dir=DATA_DIR):
    """Loads the four reference files. Anything not passed in falls back to
    the demo CSVs in data/."""
    data_dir = Path(data_dir)
    sources = {
        "vendors": vendors or data_dir / "vendors.csv",
        "pos": pos or data_dir / "purchase_orders.csv",
        "receipts": receipts or data_dir / "goods_receipts.csv",
        "paid": paid or data_dir / "paid_invoices.csv",
    }

    ref = {"vendors": clean(read_csv(sources["vendors"]), "vendors")}
    for kind in ("pos", "receipts", "paid"):
        ref[kind] = clean(read_csv(sources[kind]), kind, vendors=ref["vendors"])
    return ref


def invoices_from_csv(source) -> list[Invoice]:
    """One row per line item. Header-level fields (date, PO, tax, total...)
    can be repeated on every row or just filled in on the first one."""
    df = clean(read_csv(source), "invoices")
    if "vendor_gstin" not in df.columns and "gstin" in df.columns:
        df["vendor_gstin"] = df["gstin"]

    def first(group, col):
        if col not in group.columns:
            return None
        vals = [v for v in group[col] if pd.notna(v) and str(v) != ""]
        return vals[0] if vals else None

    invoices = []
    for (inv_no, vendor), group in df.groupby(["invoice_number", "vendor_name"], sort=False):
        items = []
        for _, row in group.iterrows():
            qty, price = float(row["quantity"] or 0), float(row["unit_price"] or 0)
            amount = row.get("amount")
            items.append(LineItem(
                sku=row["sku"],
                description=row.get("description", "") or "",
                quantity=qty,
                unit_price=price,
                amount=float(amount) if pd.notna(amount) else qty * price,
            ))

        subtotal = first(group, "subtotal")
        subtotal = float(subtotal) if subtotal is not None else sum(i.amount for i in items)
        tax = float(first(group, "tax") or 0)
        total = first(group, "total")

        invoices.append(Invoice(
            invoice_number=inv_no,
            vendor_name=vendor,
            invoice_date=first(group, "invoice_date") or "",
            vendor_gstin=first(group, "vendor_gstin"),
            po_number=first(group, "po_number"),
            bank_account=first(group, "bank_account"),
            ifsc=first(group, "ifsc"),
            line_items=items,
            subtotal=subtotal,
            tax=tax,
            total=float(total) if total is not None else subtotal + tax,
        ))
    return invoices
