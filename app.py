import io

import pandas as pd
import streamlit as st

from checker import ui
from checker.data import DATA_DIR, DataError, invoices_from_csv, load_reference_data
from checker.extract import extract_from_pdf
from checker.rules import check_batch_duplicates, run_all_checks

st.set_page_config(page_title="Invoice Checker", page_icon="🧾", layout="wide")
st.markdown(ui.CSS, unsafe_allow_html=True)

REFERENCE_FILES = {
    "vendors": ("Vendor master", "vendors.csv",
                "vendor_id, vendor_name, bank_account (+ gstin, ifsc)"),
    "pos": ("Purchase orders", "purchase_orders.csv",
            "po_number, vendor_id or vendor_name, sku, quantity, unit_price"),
    "receipts": ("Goods receipts", "goods_receipts.csv",
                 "po_number, sku, quantity_received"),
    "paid": ("Paid invoices", "paid_invoices.csv",
             "vendor_id, invoice_number, total (+ invoice_date, paid_on)"),
}


def status_of(issues):
    if any(i.severity == "high" for i in issues):
        return "On hold", "hold"
    if issues:
        return "Review", "review"
    return "OK to pay", "ok"


# ---------------------------------------------------------------- sidebar --
with st.sidebar:
    st.markdown("### 📂 Reference data")
    st.caption("Upload your own CSVs. Anything you leave empty uses the demo data. "
               "Column names are matched loosely, so 'PO No' or 'Rate' work too.")

    uploads = {}
    for key, (label, filename, cols) in REFERENCE_FILES.items():
        uploads[key] = st.file_uploader(label, type=["csv"], key=f"ref_{key}", help=f"Needs: {cols}")

    with st.expander("Download demo files as templates"):
        for key, (label, filename, _) in REFERENCE_FILES.items():
            st.download_button(f"⬇ {filename}", (DATA_DIR / filename).read_bytes(),
                               file_name=filename, mime="text/csv", use_container_width=True)

try:
    ref = load_reference_data(**uploads)
except DataError as e:
    st.error(f"Problem with your reference data: {e}")
    st.stop()
except Exception as e:
    st.error(f"Couldn't read one of the reference CSVs: {e}")
    st.stop()

with st.sidebar:
    st.markdown("---")
    for key, (label, _, _) in REFERENCE_FILES.items():
        tag = ui.pill("your file", "custom") if uploads[key] else ui.pill("demo", "demo")
        st.markdown(f'<div class="ref-row"><span>{label} · {len(ref[key])} rows</span>{tag}</div>',
                    unsafe_allow_html=True)

# ------------------------------------------------------------------- main --
st.markdown(ui.hero("🧾 Invoice Checker",
                    "Three-way match, duplicate detection and bank-detail checks before anything gets paid."),
            unsafe_allow_html=True)

tab_check, tab_ref, tab_help = st.tabs(["Check invoices", "Reference data", "How it works"])

with tab_check:
    files = st.file_uploader(
        "Drop invoice PDFs, or a CSV with many invoices (one row per line item)",
        type=["pdf", "csv"], accept_multiple_files=True,
    )

    if not files:
        st.info("Try the files in the **samples/** folder: the PDFs one by one, or "
                "**invoices_batch.csv** to check all of them at once.")
        st.stop()

    invoices, sources, failures = [], [], []
    with st.spinner("Reading invoices..."):
        for f in files:
            try:
                if f.name.lower().endswith(".csv"):
                    batch = invoices_from_csv(f)
                    invoices += batch
                    sources += [f.name] * len(batch)
                else:
                    invoices.append(extract_from_pdf(io.BytesIO(f.getvalue())))
                    sources.append(f.name)
            except Exception as e:
                failures.append((f.name, str(e)))

    for name, err in failures:
        st.error(f"**{name}**: {err}")
    if not invoices:
        st.stop()

    batch_dupes = check_batch_duplicates(invoices)
    results = []
    for idx, inv in enumerate(invoices):
        issues = run_all_checks(inv, ref) + batch_dupes.get(idx, [])
        results.append((inv, issues, sources[idx]))

    statuses = [status_of(issues)[0] for _, issues, _ in results]
    held_value = sum(inv.total for (inv, _, _), s in zip(results, statuses) if s != "OK to pay")

    c1, c2, c3, c4 = st.columns(4)
    c1.markdown(ui.kpi("Invoices checked", len(results)), unsafe_allow_html=True)
    c2.markdown(ui.kpi("OK to pay", statuses.count("OK to pay"), "good"), unsafe_allow_html=True)
    c3.markdown(ui.kpi("Need attention", len(results) - statuses.count("OK to pay"), "bad"),
                unsafe_allow_html=True)
    c4.markdown(ui.kpi("Value held back", f"₹{held_value:,.0f}", "warn"), unsafe_allow_html=True)

    st.write("")
    summary = pd.DataFrame([{
        "Status": status_of(issues)[0],
        "Vendor": inv.vendor_name,
        "Invoice": inv.invoice_number,
        "Date": inv.invoice_date,
        "PO": inv.po_number or "",
        "Total (₹)": inv.total,
        "Problems": len(issues),
        "Source": src,
    } for inv, issues, src in results])

    show = st.segmented_control("Show", ["All", "On hold", "Review", "OK to pay"], default="All")
    view = summary if show in (None, "All") else summary[summary["Status"] == show]
    badge = {"On hold": "⛔ On hold", "Review": "🟠 Review", "OK to pay": "✅ OK to pay"}
    view = view.assign(Status=view["Status"].map(badge))
    st.dataframe(view, hide_index=True, use_container_width=True,
                 column_config={"Total (₹)": st.column_config.NumberColumn(format="%.2f")})

    report = pd.DataFrame([{
        "vendor": inv.vendor_name, "invoice_number": inv.invoice_number, "total": inv.total,
        "status": status_of(issues)[0], "severity": i.severity, "rule": i.rule, "message": i.message,
    } for inv, issues, _ in results for i in issues])
    if not report.empty:
        st.download_button("⬇ Download problem report (CSV)", report.to_csv(index=False),
                           file_name="invoice_problems.csv", mime="text/csv")

    st.markdown("#### Details")
    for inv, issues, src in results:
        label, kind = status_of(issues)
        if show not in (None, "All") and label != show:
            continue
        icon = {"ok": "✅", "review": "🟠", "hold": "⛔"}[kind]
        with st.expander(f"{icon}  {inv.vendor_name}  ·  {inv.invoice_number}  ·  ₹{inv.total:,.2f}",
                         expanded=(kind == "hold" and len(results) <= 5)):
            st.markdown(ui.pill(label, kind), unsafe_allow_html=True)
            st.write("")
            if issues:
                for issue in sorted(issues, key=lambda i: i.severity != "high"):
                    st.markdown(ui.issue_card(issue), unsafe_allow_html=True)
            else:
                st.markdown('<div class="allclear">Everything matches the PO, the goods receipt '
                            'and the vendor master.</div>', unsafe_allow_html=True)

            st.write("")
            left, right = st.columns([2, 3])
            left.markdown(ui.facts_table([
                ("GSTIN", inv.vendor_gstin or "-"),
                ("Invoice date", inv.invoice_date or "-"),
                ("PO number", inv.po_number or "-"),
                ("Bank account", inv.bank_account or "-"),
                ("IFSC", inv.ifsc or "-"),
                ("Subtotal", f"{inv.subtotal:,.2f}"),
                ("Tax", f"{inv.tax:,.2f}"),
                ("Total", f"{inv.total:,.2f}"),
                ("Source file", src),
            ]), unsafe_allow_html=True)
            items = pd.DataFrame([i.model_dump() for i in inv.line_items])
            items.columns = ["SKU", "Description", "Qty", "Rate", "Amount"]
            right.dataframe(items, hide_index=True, use_container_width=True)

with tab_ref:
    st.caption("This is the data every invoice gets checked against.")
    for key, (label, _, _) in REFERENCE_FILES.items():
        st.markdown(f"**{label}**")
        st.dataframe(ref[key], hide_index=True, use_container_width=True)

with tab_help:
    st.markdown("""
**1. Load your reference data** in the sidebar: vendors, purchase orders, goods receipts and
invoices you've already paid. Leave any of them empty to use the demo files.

**2. Upload invoices.** Either text-based PDFs (one invoice each) or a CSV with lots of invoices,
one row per line item. Tax and total only need to be on the first row of each invoice.

**3. Read the results.** Each invoice gets one of three statuses:

| Status | Meaning |
|---|---|
| ⛔ On hold | Something serious: duplicate, changed bank account, price or quantity above what was agreed or received |
| 🟠 Review | Smaller things like a line that doesn't add up or a missing PO number |
| ✅ OK to pay | Matches the PO, the goods receipt and the vendor master |

**Checks that run on every invoice:** unknown vendor, line and total maths, duplicates (in your
paid history and within the same upload), bank account / IFSC changes, PO exists and belongs to
the vendor, item is on the PO, price vs PO, quantity vs PO and vs goods received.
""")
