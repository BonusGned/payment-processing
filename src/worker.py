import asyncio
import logging
import uuid
from typing import Any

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
from src.infrastructure.database.session import async_session_factory, engine
from src.infrastructure.messaging import RabbitMQPublisher
from src.infrastructure.webhook import HttpWebhookSender

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger(__name__)

MAX_DELIVERY_ATTEMPTS = 3

broker = RabbitBroker(settings.rabbitmq_url)
app = FastStream(broker)

dlx = RabbitExchange("payments.dlx", type=ExchangeType.DIRECT, durable=True)
dlq = RabbitQueue("payments.dlq", routing_key="payments.dlq", durable=True)

payment_queue = RabbitQueue(
    PAYMENT_NEW_QUEUE,
    durable=True,
    arguments={
        "x-dead-letter-exchange": "payments.dlx",
        "x-dead-letter-routing-key": "payments.dlq",
    },
)

_background_tasks: set[asyncio.Task[None]] = set()


@broker.subscriber(payment_queue, ack_policy=AckPolicy.REJECT_ON_ERROR)
async def process_payment_handler(body: dict[str, Any]) -> None:
    try:
        payment_id = uuid.UUID(body["payment_id"])
    except (KeyError, ValueError, TypeError) as e:
        logger.error("Malformed message rejected: %s body=%r", e, body)
        return

    logger.info("Processing payment %s", payment_id)
    uow = SqlUnitOfWork(async_session_factory)
    webhook_sender = HttpWebhookSender()
    use_case = ProcessPaymentUseCase(uow, webhook_sender)
    await use_case.execute(payment_id)
    logger.info("Payment %s processed", payment_id)


@broker.subscriber(dlq, dlx)
async def dlq_handler(body: dict[str, Any]) -> None:
    logger.error("Payment processing failed permanently, DLQ: %s", body)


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
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Outbox relay error")
        await asyncio.sleep(settings.outbox_poll_interval)


@app.after_startup
async def on_startup() -> None:
    task = asyncio.create_task(outbox_relay(), name="outbox-relay")
    _background_tasks.add(task)
    task.add_done_callback(_background_tasks.discard)
    logger.info("Outbox relay started")


@app.on_shutdown
async def on_shutdown() -> None:
    for task in _background_tasks:
        task.cancel()
    await asyncio.gather(*_background_tasks, return_exceptions=True)
    await engine.dispose()
    logger.info("Worker shut down cleanly")


if __name__ == "__main__":
    asyncio.run(app.run())
