"""Maple & Thimble, an online sewing-pattern shop: the team in the Stripe connection film.

Stripe reaches an Olano agent through the Stripe toolkit, which reads ``STRIPE_API_KEY`` from the
vault. Nothing Stripe is seeded: in the take the key is saved through the Vault page's own New secret
form, the toolkit is added on Odette's Tools tab, and her balance step runs the product's own
``stripe_get_balance`` against the Stripe API with the key the take just saved.

What is real, and what is not:

- **The key** is Olano's own Stripe *sandbox* secret key (``OLANO_STRIPE_SANDBOX_SECRET_KEY``, typed by
  the flow into the masked Value field). It must start ``sk_test_``; the balance step refuses anything
  else. No live key is ever read: every ``*LIVE*`` Stripe variable is dropped from this process before
  the runtime starts.
- **The balance** in Odette's reply is whatever Stripe returned at take time, for that sandbox account.
- **Odette's words** are scripted around that result.
- The one seeded vault entry (a made-up provider key) only makes the vault open itself, as on a
  deployment that sets ``OLANO_VAULT_KEY``.
"""

from __future__ import annotations

import os
from typing import Any

for _name in [k for k in os.environ if "STRIPE" in k.upper() and "LIVE" in k.upper()]:
    os.environ.pop(_name, None)  # never read, never passed on


def _balance(ctx: dict[str, Any]) -> str:
    """The product's own ``stripe_get_balance``, with the key from the vault (test mode only)."""
    from olano.security.request_context import push_request_context
    from olano.tools import stripe_tools
    from olano.tools._credentials import agent_runtime_context, get_credential

    with (
        agent_runtime_context(ctx["agent"], None),
        push_request_context(channel="api", session_id=ctx["thread_id"], is_owner=True),
    ):
        key = get_credential("STRIPE_API_KEY", "") or ""
        if not key.startswith("sk_test_"):
            raise RuntimeError(
                "The Stripe film runs on a test-mode key in the vault, and found none."
            )
        out = str(stripe_tools.stripe_get_balance.invoke({}))
    if out.startswith("["):
        raise RuntimeError(f"Stripe did not answer: {out}")
    ctx["balance"] = out
    return out


def _reply(ctx: dict[str, Any]) -> str:
    lines = [ln.strip() for ln in str(ctx.get("balance", "")).splitlines() if ln.strip()]
    rows = "\n".join(f"- **{ln.split(':', 1)[0]}**: {ln.split(':', 1)[1].strip()}" for ln in lines)
    return f"Here is the balance, straight from Stripe (test mode):\n\n{rows}\n\nI only read it. Nothing was changed."


TEAM = {
    "default_agent": "odette",
    "vault": [
        {
            "name": "OPENAI_API_KEY",
            "value": "demo-value-not-a-real-key-1",
            "description": "Model provider key",
            "category": "provider",
        },
    ],
    "agents": [
        {
            "name": "odette",
            "emoji": "🧾",
            "description": "Billing questions, payments and refunds for pattern orders.",
            "title": "Billing Desk",
            "manager": None,
            "reports": ["bram"],
        },
        {
            "name": "bram",
            "emoji": "🧵",
            "description": "Order status and pattern downloads.",
            "title": "Order Desk",
            "manager": "odette",
        },
    ],
    "files": {
        "odette": {"AGENTS.md": "# odette\n\nBilling desk at Maple & Thimble.\n"},
        "bram": {"AGENTS.md": "# bram\n\nOrder desk at Maple & Thimble.\n"},
    },
    "turns": {
        "odette": [
            {
                "steps": [
                    {"wait": 0.3},
                    {"tool": "stripe_get_balance", "args": {}, "result": _balance, "took": 0.5},
                    {"text": _reply, "wps": 24},
                ]
            },
        ],
    },
}
