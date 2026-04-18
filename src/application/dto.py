import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Any

from pydantic import BaseModel, Field, HttpUrl, UrlConstraints

from src.domain.entities import Currency, PaymentStatus

WebhookUrl = Annotated[HttpUrl, UrlConstraints(allowed_schemes=["https"])]


class CreatePaymentRequest(BaseModel):
    amount: Decimal = Field(gt=0, decimal_places=2)
    currency: Currency
    description: str = Field(min_length=1, max_length=500)
    metadata: dict[str, Any] = Field(default_factory=dict)
    webhook_url: WebhookUrl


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
