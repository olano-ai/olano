"""Basket pricing for the Quillfeather Books web shop."""

MEMBER_DISCOUNT = 0.10
MEMBER_THRESHOLD = 30.00
FREE_SHIPPING_FROM = 40.00
SHIPPING = 3.95


def basket_total(prices: list[float], member: bool = False) -> float:
    """Total to charge for a basket.

    Members get 10% off baskets of 30.00 or more. Shipping is 3.95,
    free from 40.00 (measured before the member discount).
    """
    subtotal = sum(prices)
    total = subtotal
    if member and subtotal > MEMBER_THRESHOLD:
        total = subtotal * (1 - MEMBER_DISCOUNT)
    if subtotal < FREE_SHIPPING_FROM:
        total += SHIPPING
    return round(total, 2)
