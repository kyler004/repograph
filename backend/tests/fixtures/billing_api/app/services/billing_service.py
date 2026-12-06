from datetime import datetime, timezone

from app.models.invoice import Invoice
from app.services.payment_gateway import charge_card
from app.services.tax_calculator import calculate_tax

_INVOICE_STORE: dict[str, Invoice] = {}


def list_all_invoices() -> list[dict]:
    return [inv.to_dict() for inv in _INVOICE_STORE.values()]


def create_invoice_record(customer_id: str, subtotal_cents: int) -> dict:
    tax_cents = calculate_tax(subtotal_cents=subtotal_cents, region="US-CA")
    total_cents = subtotal_cents + tax_cents
    invoice = Invoice(
        id=f"inv_{len(_INVOICE_STORE) + 1}",
        created_at=datetime.now(timezone.utc),
        customer_id=customer_id,
        subtotal_cents=subtotal_cents,
        tax_cents=tax_cents,
        total_cents=total_cents,
    )
    _INVOICE_STORE[invoice.id] = invoice
    return invoice.to_dict()


def get_invoice_by_id(invoice_id: str) -> dict:
    inv = _INVOICE_STORE.get(invoice_id)
    if inv is None:
        return {"id": invoice_id, "status": "missing"}
    return inv.to_dict()


def process_invoice_payment(invoice_id: str, payment_token: str) -> dict:
    inv = _INVOICE_STORE.get(invoice_id)
    amount = inv.total_cents if inv else 1000
    receipt = charge_card(amount_cents=amount, payment_token=payment_token)
    if inv is not None:
        inv.mark_paid()
    return {"invoice_id": invoice_id, "receipt": receipt}


def _legacy_reconcile(batch_id: str) -> int:
    """Dead internal helper kept for diagnostics verification."""
    return len(batch_id)
