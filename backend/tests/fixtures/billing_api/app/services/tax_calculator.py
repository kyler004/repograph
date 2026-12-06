from app.services.discount_rules import compute_discount_rate


def calculate_tax(subtotal_cents: int, region: str) -> int:
    discount_rate = compute_discount_rate(region=region)
    taxable = int(subtotal_cents * (1.0 - discount_rate))
    return int(round(taxable * 0.0825))


def get_base_tax_rate(region: str) -> float:
    return 0.0825 if region.startswith("US") else 0.15
