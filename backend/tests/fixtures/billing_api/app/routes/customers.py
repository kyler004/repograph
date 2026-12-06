from fastapi import APIRouter

router = APIRouter(prefix="/customers", tags=["customers"])


@router.get("/{customer_id}")
def get_customer(customer_id: str) -> dict:
    return {"id": customer_id, "tier": "enterprise", "active": True}
