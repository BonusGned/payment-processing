import asyncio
import logging
import random
import uuid

from src.application.dto import CreatePaymentRequest, PaymentCreatedResponse, PaymentResponse
from src.domain.entities import OutboxEvent, Payment, PaymentStatus
from src.domain.ports import UnitOfWork, WebhookSender

logger = logging.getLogger(__name__)

PAYMENT_NEW_QUEUE = "payments.new"
MAX_WEBHOOK_RETRIES = 3


class CreatePaymentUseCase:
    def __init__(self, uow: UnitOfWork) -> None:
        self._uow = uow

    async def execute(
        self, request: CreatePaymentRequest, idempotency_key: str
    ) -> PaymentCreatedResponse:
        async with self._uow:
            existing = await self._uow.payments.get_by_idempotency_key(idempotency_key)
            if existing:
                return PaymentCreatedResponse(
                    id=existing.id,
                    status=existing.status,
                    created_at=existing.created_at,
                )

            payment = Payment(
                amount=request.amount,
                currency=request.currency,
                description=request.description,
                webhook_url=str(request.webhook_url),
                idempotency_key=idempotency_key,
                metadata=request.metadata,
            )
            await self._uow.payments.save(payment)

            outbox_event = OutboxEvent(
                event_type="payment.created",
                payload={"payment_id": str(payment.id)},
            )
            await self._uow.outbox.save(outbox_event)
            await self._uow.commit()

        return PaymentCreatedResponse(
            id=payment.id,
            status=payment.status,
            created_at=payment.created_at,
        )


class GetPaymentUseCase:
    def __init__(self, uow: UnitOfWork) -> None:
        self._uow = uow

    async def execute(self, payment_id: uuid.UUID) -> PaymentResponse | None:
        async with self._uow:
            payment = await self._uow.payments.get_by_id(payment_id)
            if not payment:
                return None
            return PaymentResponse(
                id=payment.id,
                amount=payment.amount,
                currency=payment.currency,
                description=payment.description,
                metadata=payment.metadata,
                status=payment.status,
                idempotency_key=payment.idempotency_key,
                webhook_url=payment.webhook_url,
                created_at=payment.created_at,
                processed_at=payment.processed_at,
            )


class ProcessPaymentUseCase:
    def __init__(self, uow: UnitOfWork, webhook_sender: WebhookSender) -> None:
        self._uow = uow
        self._webhook_sender = webhook_sender

    async def execute(self, payment_id: uuid.UUID) -> None:
        async with self._uow:
            payment = await self._uow.payments.get_by_id(payment_id)
            if not payment:
                logger.error("Payment %s not found", payment_id)
                return
            if payment.status != PaymentStatus.PENDING:
                logger.info("Payment %s already processed (status: %s)", payment_id, payment.status)
                return

        delay = random.uniform(2.0, 5.0)
        await asyncio.sleep(delay)

        success = random.random() < 0.9
        if success:
            payment.mark_succeeded()
        else:
            payment.mark_failed()

        async with self._uow:
            updated = await self._uow.payments.update_status(payment)
            if not updated:
                logger.info("Payment %s already processed by another worker", payment_id)
                return
            await self._uow.commit()

        await self._send_webhook(payment)

    async def _send_webhook(self, payment: Payment) -> None:
        payload = {
            "payment_id": str(payment.id),
            "status": payment.status.value,
            "amount": str(payment.amount),
            "currency": payment.currency.value,
            "processed_at": payment.processed_at.isoformat() if payment.processed_at else None,
        }
        for attempt in range(MAX_WEBHOOK_RETRIES):
            if await self._webhook_sender.send(payment.webhook_url, payload):
                logger.info("Webhook sent for payment %s", payment.id)
                return
            if attempt < MAX_WEBHOOK_RETRIES - 1:
                backoff = 2**attempt
                logger.warning(
                    "Webhook attempt %d failed for payment %s, retrying in %ds",
                    attempt + 1,
                    payment.id,
                    backoff,
                )
                await asyncio.sleep(backoff)
        logger.error("All webhook attempts failed for payment %s", payment.id)
