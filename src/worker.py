import asyncio
import json
import logging
import uuid

from faststream import AckPolicy, FastStream
from faststream.rabbit import (
    ExchangeType,
    RabbitBroker,
    RabbitExchange,
    RabbitQueue,
)

from src.application.use_cases import PAYMENT_NEW_QUEUE, ProcessPaymentUseCase
from src.config import settings
from src.infrastructure.database.repositories import SqlUnitOfWork
from src.infrastructure.database.session import async_session_factory
from src.infrastructure.messaging import RabbitMQPublisher
from src.infrastructure.webhook import HttpWebhookSender

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger(__name__)

MAX_DELIVERY_ATTEMPTS = 3

broker = RabbitBroker(settings.rabbitmq_url)
app = FastStream(broker)

dlx = RabbitExchange("payments.dlx", type=ExchangeType.DIRECT)
dlq = RabbitQueue("payments.dlq", routing_key="payments.dlq")

payment_queue = RabbitQueue(
    PAYMENT_NEW_QUEUE,
    arguments={
        "x-dead-letter-exchange": "payments.dlx",
        "x-dead-letter-routing-key": "payments.dlq",
    },
)


@broker.subscriber(payment_queue, ack_policy=AckPolicy.REJECT_ON_ERROR)
async def process_payment_handler(body: str) -> None:
    data = json.loads(body)
    payment_id = uuid.UUID(data["payment_id"])

    for attempt in range(MAX_DELIVERY_ATTEMPTS):
        try:
            logger.info(
                "Processing payment %s (attempt %d/%d)",
                payment_id,
                attempt + 1,
                MAX_DELIVERY_ATTEMPTS,
            )
            uow = SqlUnitOfWork(async_session_factory)
            webhook_sender = HttpWebhookSender()
            use_case = ProcessPaymentUseCase(uow, webhook_sender)
            await use_case.execute(payment_id)
            logger.info("Payment %s processed", payment_id)
            return
        except Exception:
            logger.exception(
                "Attempt %d/%d failed for payment %s",
                attempt + 1,
                MAX_DELIVERY_ATTEMPTS,
                payment_id,
            )
            if attempt < MAX_DELIVERY_ATTEMPTS - 1:
                await asyncio.sleep(2**attempt)

    raise RuntimeError(f"All {MAX_DELIVERY_ATTEMPTS} attempts failed for payment {payment_id}")


@broker.subscriber(dlq, dlx)
async def dlq_handler(body: str) -> None:
    logger.error("Payment processing failed permanently, message moved to DLQ: %s", body)


async def outbox_relay() -> None:
    publisher = RabbitMQPublisher(broker)
    while True:
        try:
            uow = SqlUnitOfWork(async_session_factory)
            async with uow:
                events = await uow.outbox.get_pending(settings.outbox_batch_size)
                for event in events:
                    try:
                        await publisher.publish(PAYMENT_NEW_QUEUE, event.payload)
                        await uow.outbox.mark_sent(event.id)
                    except Exception:
                        logger.exception("Failed to publish outbox event %s", event.id)
                        await uow.outbox.increment_retries(event.id)
                        if event.retries + 1 >= MAX_DELIVERY_ATTEMPTS:
                            await uow.outbox.mark_failed(event.id)
                await uow.commit()
        except Exception:
            logger.exception("Outbox relay error")
        await asyncio.sleep(settings.outbox_poll_interval)


@app.after_startup
async def on_startup() -> None:
    asyncio.create_task(outbox_relay())
    logger.info("Outbox relay started")


if __name__ == "__main__":
    asyncio.run(app.run())
