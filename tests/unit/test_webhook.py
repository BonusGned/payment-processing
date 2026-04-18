from unittest.mock import AsyncMock

import httpx

from src.infrastructure.webhook import HttpWebhookSender


class TestHttpWebhookSender:
    async def test_send_success(self) -> None:
        mock_client = AsyncMock(spec=httpx.AsyncClient)
        mock_client.post = AsyncMock(
            return_value=httpx.Response(200, request=httpx.Request("POST", "https://example.com"))
        )

        sender = HttpWebhookSender(client=mock_client)
        result = await sender.send("https://example.com/hook", {"key": "value"})

        assert result is True
        mock_client.post.assert_called_once_with(
            "https://example.com/hook", json={"key": "value"}
        )

    async def test_send_failure_http_error(self) -> None:
        mock_client = AsyncMock(spec=httpx.AsyncClient)
        mock_client.post = AsyncMock(side_effect=httpx.ConnectError("Connection refused"))

        sender = HttpWebhookSender(client=mock_client)
        result = await sender.send("https://example.com/hook", {"key": "value"})

        assert result is False

    async def test_send_failure_status_error(self) -> None:
        mock_client = AsyncMock(spec=httpx.AsyncClient)
        mock_response = httpx.Response(
            500, request=httpx.Request("POST", "https://example.com")
        )
        mock_client.post = AsyncMock(return_value=mock_response)

        sender = HttpWebhookSender(client=mock_client)
        result = await sender.send("https://example.com/hook", {"key": "value"})

        assert result is False
