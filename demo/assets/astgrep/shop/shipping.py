import requests

HELP = "Uses requests.post to book a courier."


def book(order_id: str) -> str:
    reply = requests.post("https://courier.example/book", json={"order": order_id})
    return reply.json()["tracking"]


def cancel(tracking: str) -> None:
    requests.post(
        f"https://courier.example/cancel/{tracking}",
        timeout=10,
    )
