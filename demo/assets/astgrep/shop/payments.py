import requests

API = "https://payments.example"


def charge(order_id: str, cents: int) -> dict:
    # requests.post without a timeout can hang the checkout
    return requests.post(
        f"{API}/charges",
        json={"order": order_id, "amount": cents},
    ).json()


def refund(charge_id: str) -> dict:
    return requests.post(f"{API}/refunds/{charge_id}", timeout=10).json()
