import json
import logging
from typing import Any

from faststream.rabbit import RabbitBroker

from src.domain.ports import MessagePublisher

logger = logging.getLogger(__name__)


class RabbitMQPublisher(MessagePublisher):
    def __init__(self, broker: RabbitBroker) -> None:
        self._broker = broker

    async def publish(self, queue: str, message: dict[str, Any]) -> None:
        await self._broker.publish(json.dumps(message), queue=queue)
        logger.info("Published message to queue=%s", queue)
