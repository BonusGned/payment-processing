import contextlib
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any, Self

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.domain.entities import (
    Currency,
    OutboxEvent,
    OutboxStatus,
    Payment,
    PaymentStatus,
)
from src.domain.ports import OutboxRepository, PaymentRepository, UnitOfWork
from src.infrastructure.database.models import OutboxModel, PaymentModel


class SqlPaymentRepository(PaymentRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def save(self, payment: Payment) -> None:
        model = PaymentModel(
            id=payment.id,
            amount=payment.amount,
            currency=payment.currency.value,
            description=payment.description,
            metadata_=payment.metadata,
            status=payment.status.value,
            idempotency_key=payment.idempotency_key,
            webhook_url=payment.webhook_url,
            created_at=payment.created_at,
            processed_at=payment.processed_at,
        )
        self._session.add(model)

    async def get_by_id(self, payment_id: uuid.UUID) -> Payment | None:
        result = await self._session.get(PaymentModel, payment_id)
        return self._to_entity(result) if result else None

    async def get_by_idempotency_key(self, key: str) -> Payment | None:
        stmt = select(PaymentModel).where(PaymentModel.idempotency_key == key)
        result = await self._session.execute(stmt)
        model = result.scalar_one_or_none()
        return self._to_entity(model) if model else None

    async def update_status(self, payment: Payment) -> bool:
        stmt = (
            update(PaymentModel)
            .where(
                PaymentModel.id == payment.id,
                PaymentModel.status == PaymentStatus.PENDING.value,
            )
            .values(status=payment.status.value, processed_at=payment.processed_at)
        )
        result = await self._session.execute(stmt)
        return result.rowcount > 0

    @staticmethod
    def _to_entity(model: PaymentModel) -> Payment:
        return Payment(
            id=model.id,
            amount=model.amount,
            currency=Currency(model.currency),
            description=model.description,
            metadata=model.metadata_ or {},
            status=PaymentStatus(model.status),
            idempotency_key=model.idempotency_key,
            webhook_url=model.webhook_url,
            created_at=model.created_at,
            processed_at=model.processed_at,
        )


class SqlOutboxRepository(OutboxRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def save(self, event: OutboxEvent) -> None:
        model = OutboxModel(
            id=event.id,
            event_type=event.event_type,
            payload=event.payload,
            status=event.status.value,
            retries=event.retries,
            created_at=event.created_at,
            sent_at=event.sent_at,
        )
        self._session.add(model)

    async def get_pending(self, limit: int) -> list[OutboxEvent]:
        stmt = (
            select(OutboxModel)
            .where(OutboxModel.status == OutboxStatus.PENDING.value)
            .order_by(OutboxModel.created_at)
            .limit(limit)
            .with_for_update(skip_locked=True)
        )
        result = await self._session.execute(stmt)
        return [self._to_entity(m) for m in result.scalars().all()]

    async def mark_sent(self, event_id: uuid.UUID) -> None:
        model = await self._session.get(OutboxModel, event_id)
        if model:
            model.status = OutboxStatus.SENT.value
            model.sent_at = datetime.now(UTC)

    async def mark_failed(self, event_id: uuid.UUID) -> None:
        model = await self._session.get(OutboxModel, event_id)
        if model:
            model.status = OutboxStatus.FAILED.value

    async def increment_retries(self, event_id: uuid.UUID) -> None:
        model = await self._session.get(OutboxModel, event_id)
        if model:
            model.retries += 1

    @staticmethod
    def _to_entity(model: OutboxModel) -> OutboxEvent:
        return OutboxEvent(
            id=model.id,
            event_type=model.event_type,
            payload=model.payload,
            status=OutboxStatus(model.status),
            retries=model.retries,
            created_at=model.created_at,
            sent_at=model.sent_at,
        )


class SqlUnitOfWork(UnitOfWork):
    def __init__(self, session_factory: Callable[[], AsyncSession]) -> None:
        self._session_factory = session_factory
        self._session: AsyncSession | None = None

    async def __aenter__(self) -> Self:
        self._session = self._session_factory()
        self.payments = SqlPaymentRepository(self._session)
        self.outbox = SqlOutboxRepository(self._session)
        return self

    async def __aexit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        if self._session is None:
            return
        try:
            if exc_type is not None:
                with contextlib.suppress(Exception):
                    await self._session.rollback()
        finally:
            await self._session.close()
            self._session = None

    async def commit(self) -> None:
        assert self._session is not None, "UnitOfWork is not entered"
        await self._session.commit()

    async def rollback(self) -> None:
        assert self._session is not None, "UnitOfWork is not entered"
        await self._session.rollback()
