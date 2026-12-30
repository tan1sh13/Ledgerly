"""Bits of HTML/CSS for the Streamlit app, kept out of app.py so it stays readable."""
from html import escape

CSS = """
<style>
#MainMenu, footer {visibility: hidden;}
.block-container {padding-top: 2rem; max-width: 1200px;}

.hero {
    background: linear-gradient(120deg, #2b1d6b 0%, #4b2fc9 45%, #0fb5ae 100%);
    border-radius: 18px;
    padding: 28px 32px;
    margin-bottom: 1.5rem;
    box-shadow: 0 10px 30px rgba(76, 47, 201, 0.25);
}
.hero h1 {color: #fff; font-size: 2.1rem; margin: 0 0 6px 0; letter-spacing: -0.5px;}
.hero p {color: rgba(255,255,255,0.85); margin: 0; font-size: 1.02rem;}

.kpi {
    background: #171b26;
    border: 1px solid #262c3b;
    border-radius: 14px;
    padding: 18px 20px;
}
.kpi .label {color: #9aa3b8; font-size: 0.8rem; text-transform: uppercase; letter-spacing: 0.08em;}
.kpi .value {color: #fff; font-size: 1.9rem; font-weight: 700; margin-top: 4px;}
.kpi.good .value {color: #3ddc97;}
.kpi.bad .value {color: #ff6b81;}
.kpi.warn .value {color: #ffb547;}

.pill {
    display: inline-block; padding: 3px 12px; border-radius: 999px;
    font-size: 0.78rem; font-weight: 600; letter-spacing: 0.02em;
}
.pill.ok {background: rgba(61,220,151,0.15); color: #3ddc97;}
.pill.hold {background: rgba(255,107,129,0.15); color: #ff6b81;}
.pill.review {background: rgba(255,181,71,0.15); color: #ffb547;}
.pill.demo {background: rgba(154,163,184,0.15); color: #9aa3b8;}
.pill.custom {background: rgba(124,92,255,0.18); color: #a996ff;}

.issue {
    border-left: 4px solid #ffb547;
    background: #1b1f2b;
    border-radius: 8px;
    padding: 10px 14px;
    margin: 6px 0;
}
.issue.high {border-left-color: #ff6b81;}
.issue .rule {font-weight: 700; color: #fff; margin-right: 6px;}
.issue .msg {color: #c8cede;}

.allclear {
    background: rgba(61,220,151,0.08);
    border: 1px solid rgba(61,220,151,0.35);
    border-radius: 10px; padding: 12px 16px; color: #3ddc97;
}

.facts {width: 100%; border-collapse: collapse;}
.facts td {padding: 6px 4px; border-bottom: 1px solid #232838; font-size: 0.92rem;}
.facts td:first-child {color: #9aa3b8; width: 40%;}

.ref-row {display: flex; justify-content: space-between; align-items: center; margin: 4px 0;}
</style>
"""


def hero(title, subtitle):
    return f'<div class="hero"><h1>{escape(title)}</h1><p>{escape(subtitle)}</p></div>'


def kpi(label, value, tone=""):
    return f'<div class="kpi {tone}"><div class="label">{escape(label)}</div><div class="value">{escape(str(value))}</div></div>'


def pill(text, kind):
    return f'<span class="pill {kind}">{escape(text)}</span>'


RULE_TITLES = {
    "unknown_vendor": "Unknown vendor",
    "line_amount": "Line doesn't add up",
    "subtotal": "Subtotal mismatch",
    "total": "Total mismatch",
    "duplicate": "Already paid",
    "possible_duplicate": "Possible duplicate",
    "duplicate_in_batch": "Duplicate in upload",
    "bank_changed": "Bank details changed",
    "no_po": "No PO number",
    "po_not_found": "PO not found",
    "po_vendor": "PO belongs to another vendor",
    "not_on_po": "Item not on PO",
    "price_above_po": "Price above PO",
    "qty_above_po": "More than ordered",
    "qty_above_received": "More than received",
}


def issue_card(issue):
    title = RULE_TITLES.get(issue.rule, issue.rule.replace("_", " ").capitalize())
    return (f'<div class="issue {issue.severity}"><span class="rule">{escape(title)}</span>'
            f'<span class="msg">{escape(issue.message)}</span></div>')


def facts_table(rows):
    body = "".join(f"<tr><td>{escape(k)}</td><td>{escape(str(v))}</td></tr>" for k, v in rows)
    return f'<table class="facts">{body}</table>'
