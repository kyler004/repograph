from dataclasses import dataclass
from datetime import datetime


@dataclass
class BaseEntity:
    id: str
    created_at: datetime

    def to_dict(self) -> dict:
        return {"id": self.id, "created_at": self.created_at.isoformat()}


@dataclass
class Invoice(BaseEntity):
    customer_id: str
    subtotal_cents: int
    tax_cents: int
    total_cents: int
    status: str = "pending"

    def mark_paid(self) -> None:
        self.status = "paid"
