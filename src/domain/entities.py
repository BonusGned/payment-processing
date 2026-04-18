import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any


class PaymentStatus(StrEnum):
    PENDING = "pending"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class Currency(StrEnum):
    RUB = "RUB"
    USD = "USD"
    EUR = "EUR"


class OutboxStatus(StrEnum):
    PENDING = "pending"
    SENT = "sent"
    FAILED = "failed"


def _utcnow() -> datetime:
    return datetime.now(UTC)


@dataclass
class Payment:
    amount: Decimal
    currency: Currency
    description: str
    webhook_url: str
    idempotency_key: str
    id: uuid.UUID = field(default_factory=uuid.uuid4)
    status: PaymentStatus = PaymentStatus.PENDING
    metadata: dict[str, Any] = field(default_factory=dict)
    created_at: datetime = field(default_factory=_utcnow)
    processed_at: datetime | None = None

    def mark_succeeded(self) -> None:
        self.status = PaymentStatus.SUCCEEDED
        self.processed_at = _utcnow()

    def mark_failed(self) -> None:
        self.status = PaymentStatus.FAILED
        self.processed_at = _utcnow()


@dataclass
class OutboxEvent:
    event_type: str
    payload: dict[str, Any]
    id: uuid.UUID = field(default_factory=uuid.uuid4)
    status: OutboxStatus = OutboxStatus.PENDING
    retries: int = 0
    created_at: datetime = field(default_factory=_utcnow)
    sent_at: datetime | None = None

    def mark_sent(self) -> None:
        self.status = OutboxStatus.SENT
        self.sent_at = _utcnow()

    def mark_failed(self) -> None:
        self.status = OutboxStatus.FAILED

    def increment_retries(self) -> None:
        self.retries += 1
