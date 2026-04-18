import logging
from typing import Any

import httpx

from src.domain.ports import WebhookSender

logger = logging.getLogger(__name__)

_DEFAULT_TIMEOUT = 10.0


class HttpWebhookSender(WebhookSender):
    def __init__(self, client: httpx.AsyncClient | None = None) -> None:
        self._external_client = client

    async def send(self, url: str, payload: dict[str, Any]) -> bool:
        if self._external_client:
            return await self._do_send(self._external_client, url, payload)
        async with httpx.AsyncClient(timeout=_DEFAULT_TIMEOUT) as client:
            return await self._do_send(client, url, payload)

    @staticmethod
    async def _do_send(client: httpx.AsyncClient, url: str, payload: dict[str, Any]) -> bool:
        try:
            response = await client.post(url, json=payload)
            response.raise_for_status()
            return True
        except httpx.HTTPError as e:
            logger.warning("Webhook to %s failed: %s", url, e)
            return False
