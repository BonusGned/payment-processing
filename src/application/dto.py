import ipaddress
import socket
import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Any

from pydantic import BaseModel, Field, HttpUrl, UrlConstraints, field_validator

from src.config import settings
from src.domain.entities import Currency, PaymentStatus

WebhookUrl = Annotated[HttpUrl, UrlConstraints(allowed_schemes=["https"])]


def _is_public_host(host: str) -> bool:
    try:
        infos = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
    except socket.gaierror:
        return False
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            return False
    return bool(infos)


class CreatePaymentRequest(BaseModel):
    amount: Decimal = Field(gt=0, decimal_places=2)
    currency: Currency
    description: str = Field(min_length=1, max_length=500)
    metadata: dict[str, Any] = Field(default_factory=dict)
    webhook_url: WebhookUrl

    @field_validator("webhook_url")
    @classmethod
    def _forbid_private_hosts(cls, v: HttpUrl) -> HttpUrl:
        if settings.allow_private_webhook_hosts:
            return v
        host = v.host or ""
        if not _is_public_host(host):
            raise ValueError("webhook_url must resolve to a public, non-reserved host")
        return v


class PaymentResponse(BaseModel):
    id: uuid.UUID
    amount: Decimal
    currency: Currency
    description: str
    metadata: dict[str, Any]
    status: PaymentStatus
    idempotency_key: str
    webhook_url: str
    created_at: datetime
    processed_at: datetime | None


class PaymentCreatedResponse(BaseModel):
    id: uuid.UUID
    status: PaymentStatus
    created_at: datetime
