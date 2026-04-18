import uuid
from decimal import Decimal
from typing import Any

from src.domain.entities import Currency, Payment


def make_payment(**overrides: Any) -> Payment:
    defaults = {
        "id": uuid.uuid4(),
        "amount": Decimal("100.00"),
        "currency": Currency.USD,
        "description": "Test payment",
        "webhook_url": "https://example.com/webhook",
        "idempotency_key": str(uuid.uuid4()),
        "metadata": {},
    }
    defaults.update(overrides)
    return Payment(**defaults)
