def charge_card(amount_cents: int, payment_token: str) -> dict:
    if amount_cents <= 0:
        raise ValueError("Charge amount must be positive")
    return {
        "charged_cents": amount_cents,
        "token_last4": payment_token[-4:],
        "status": "settled",
    }
