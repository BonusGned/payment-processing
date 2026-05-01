import uuid
from typing import Annotated

from fastapi import APIRouter, Header, HTTPException, status

from src.api.dependencies import ApiKeyDep, UnitOfWorkDep
from src.application.dto import CreatePaymentRequest, PaymentCreatedResponse, PaymentResponse
from src.application.use_cases import CreatePaymentUseCase, GetPaymentUseCase

router = APIRouter(prefix="/api/v1/payments", tags=["payments"])

IdempotencyKey = Annotated[
    str,
    Header(
        alias="Idempotency-Key",
        min_length=8,
        max_length=128,
        pattern=r"^[A-Za-z0-9_\-]+$",
    ),
]


@router.post("", status_code=status.HTTP_202_ACCEPTED, response_model=PaymentCreatedResponse)
async def create_payment(
    body: CreatePaymentRequest,
    uow: UnitOfWorkDep,
    _api_key: ApiKeyDep,
    idempotency_key: IdempotencyKey,
) -> PaymentCreatedResponse:
    use_case = CreatePaymentUseCase(uow)
    return await use_case.execute(body, idempotency_key)


@router.get("/{payment_id}", response_model=PaymentResponse)
async def get_payment(
    payment_id: uuid.UUID,
    uow: UnitOfWorkDep,
    _api_key: ApiKeyDep,
) -> PaymentResponse:
    use_case = GetPaymentUseCase(uow)
    result = await use_case.execute(payment_id)
    if not result:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Payment not found")
    return result
