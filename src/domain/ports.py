import uuid
from abc import ABC, abstractmethod
from typing import Any, Self

from src.domain.entities import OutboxEvent, Payment


class PaymentRepository(ABC):
    @abstractmethod
    async def save(self, payment: Payment) -> None: ...

    @abstractmethod
    async def get_by_id(self, payment_id: uuid.UUID) -> Payment | None: ...

    @abstractmethod
    async def get_by_idempotency_key(self, key: str) -> Payment | None: ...

    @abstractmethod
    async def update_status(self, payment: Payment) -> bool: ...


class OutboxRepository(ABC):
    @abstractmethod
    async def save(self, event: OutboxEvent) -> None: ...

    @abstractmethod
    async def get_pending(self, limit: int) -> list[OutboxEvent]: ...

    @abstractmethod
    async def mark_sent(self, event_id: uuid.UUID) -> None: ...

    @abstractmethod
    async def mark_failed(self, event_id: uuid.UUID) -> None: ...

    @abstractmethod
    async def increment_retries(self, event_id: uuid.UUID) -> None: ...


class UnitOfWork(ABC):
    payments: PaymentRepository
    outbox: OutboxRepository

    @abstractmethod
    async def __aenter__(self: Self) -> Self: ...

    @abstractmethod
    async def __aexit__(self: Self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None: ...

    @abstractmethod
    async def commit(self) -> None: ...

    @abstractmethod
    async def rollback(self) -> None: ...


class MessagePublisher(ABC):
    @abstractmethod
    async def publish(self, queue: str, message: dict[str, Any]) -> None: ...


class WebhookSender(ABC):
    @abstractmethod
    async def send(self, url: str, payload: dict[str, Any]) -> bool: ...
