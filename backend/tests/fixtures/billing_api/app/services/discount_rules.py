from app.services.tax_calculator import get_base_tax_rate


def compute_discount_rate(region: str) -> float:
    base = get_base_tax_rate(region)
    return 0.05 if base < 0.10 else 0.02
