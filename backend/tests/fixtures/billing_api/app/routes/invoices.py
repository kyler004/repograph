from fastapi import APIRouter

from app.services.billing_service import (
    create_invoice_record,
    get_invoice_by_id,
    list_all_invoices,
    process_invoice_payment,
)

router = APIRouter(prefix="/invoices", tags=["invoices"])


@router.get("")
def list_invoices() -> list[dict]:
    return list_all_invoices()


@router.post("")
def create_invoice(customer_id: str, subtotal_cents: int) -> dict:
    return create_invoice_record(customer_id=customer_id, subtotal_cents=subtotal_cents)


@router.get("/{invoice_id}")
def get_invoice(invoice_id: str) -> dict:
    return get_invoice_by_id(invoice_id=invoice_id)


@router.post("/{invoice_id}/pay")
def pay_invoice(invoice_id: str, payment_token: str) -> dict:
    return process_invoice_payment(invoice_id=invoice_id, payment_token=payment_token)


@router.delete("/{invoice_id}/archive")
def archive_invoice_legacy(invoice_id: str) -> dict:
    return {"archived": invoice_id}
