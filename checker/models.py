from typing import Optional

from pydantic import BaseModel


class LineItem(BaseModel):
    sku: str
    description: str
    quantity: float
    unit_price: float
    amount: float


class Invoice(BaseModel):
    invoice_number: str
    invoice_date: str  # YYYY-MM-DD
    vendor_name: str
    vendor_gstin: Optional[str] = None
    po_number: Optional[str] = None
    bank_account: Optional[str] = None
    ifsc: Optional[str] = None
    currency: str = "INR"
    line_items: list[LineItem]
    subtotal: float
    tax: float
    total: float


class Issue(BaseModel):
    rule: str
    severity: str  # "high" or "medium"
    message: str
