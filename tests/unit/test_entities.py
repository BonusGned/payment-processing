import uuid
from datetime import UTC
from decimal import Decimal

from src.domain.entities import (
    Currency,
    OutboxEvent,
    OutboxStatus,
    Payment,
    PaymentStatus,
)


class TestPayment:
    def test_create_payment_defaults(self):
        payment = Payment(
            amount=Decimal("99.99"),
            currency=Currency.USD,
            description="Order #1",
            webhook_url="https://example.com/hook",
            idempotency_key="key-1",
        )
        assert payment.status == PaymentStatus.PENDING
        assert payment.processed_at is None
        assert isinstance(payment.id, uuid.UUID)
        assert payment.created_at.tzinfo == UTC

    def test_mark_succeeded(self):
        payment = Payment(
            amount=Decimal("50.00"),
            currency=Currency.EUR,
            description="Test",
            webhook_url="https://example.com/hook",
            idempotency_key="key-2",
        )
        payment.mark_succeeded()
        assert payment.status == PaymentStatus.SUCCEEDED
        assert payment.processed_at is not None

    def test_mark_failed(self):
        payment = Payment(
            amount=Decimal("50.00"),
            currency=Currency.RUB,
            description="Test",
            webhook_url="https://example.com/hook",
            idempotency_key="key-3",
        )
        payment.mark_failed()
        assert payment.status == PaymentStatus.FAILED
        assert payment.processed_at is not None


class TestOutboxEvent:
    def test_create_event_defaults(self):
        event = OutboxEvent(event_type="payment.created", payload={"payment_id": "123"})
        assert event.status == OutboxStatus.PENDING
        assert event.retries == 0
        assert event.sent_at is None

    def test_mark_sent(self):
        event = OutboxEvent(event_type="payment.created", payload={})
        event.mark_sent()
        assert event.status == OutboxStatus.SENT
        assert event.sent_at is not None

    def test_mark_failed(self):
        event = OutboxEvent(event_type="payment.created", payload={})
        event.mark_failed()
        assert event.status == OutboxStatus.FAILED

    def test_increment_retries(self):
        event = OutboxEvent(event_type="payment.created", payload={})
        event.increment_retries()
        event.increment_retries()
        assert event.retries == 2
