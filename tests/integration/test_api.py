import uuid
from collections.abc import AsyncGenerator
from decimal import Decimal

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from src.api.app import create_app
from src.api.dependencies import get_uow, verify_api_key
from src.infrastructure.database.models import OutboxModel, PaymentModel
from src.infrastructure.database.repositories import SqlUnitOfWork
from tests.fixtures import make_payment

API_KEY = "test-api-key-0123456789"


@pytest.fixture
def app(session_factory: async_sessionmaker[AsyncSession]):
    application = create_app()
    application.dependency_overrides[get_uow] = lambda: SqlUnitOfWork(session_factory)
    application.dependency_overrides[verify_api_key] = lambda: API_KEY
    return application


@pytest.fixture
async def client(app) -> AsyncGenerator[AsyncClient]:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


class TestCreatePayment:
    async def test_create_payment_success(
        self,
        client: AsyncClient,
        session_factory: async_sessionmaker[AsyncSession],
    ) -> None:
        response = await client.post(
            "/api/v1/payments",
            json={
                "amount": "100.00",
                "currency": "USD",
                "description": "Test payment",
                "webhook_url": "https://example.com/webhook",
            },
            headers={"Idempotency-Key": "test-key-0001", "X-API-Key": API_KEY},
        )
        assert response.status_code == 202
        data = response.json()
        assert data["status"] == "pending"
        assert "id" in data

        async with session_factory() as session:
            row = await session.get(PaymentModel, uuid.UUID(data["id"]))
            assert row is not None
            assert row.amount == Decimal("100.00")
            assert row.idempotency_key == "test-key-0001"

            events = (
                await session.execute(
                    select(OutboxModel).where(OutboxModel.event_type == "payment.created")
                )
            ).scalars().all()
            assert len(events) == 1

    async def test_create_payment_idempotent(self, client: AsyncClient) -> None:
        payload = {
            "amount": "50.00",
            "currency": "EUR",
            "description": "Idempotent test",
            "webhook_url": "https://example.com/webhook",
        }
        headers = {"Idempotency-Key": "idem-0001", "X-API-Key": API_KEY}

        r1 = await client.post("/api/v1/payments", json=payload, headers=headers)
        r2 = await client.post("/api/v1/payments", json=payload, headers=headers)

        assert r1.status_code == 202
        assert r2.status_code == 202
        assert r1.json()["id"] == r2.json()["id"]

    async def test_create_payment_concurrent_same_key(self, client: AsyncClient) -> None:
        import asyncio

        payload = {
            "amount": "25.00",
            "currency": "USD",
            "description": "Race test",
            "webhook_url": "https://example.com/webhook",
        }
        headers = {"Idempotency-Key": "race-0001", "X-API-Key": API_KEY}

        r1, r2 = await asyncio.gather(
            client.post("/api/v1/payments", json=payload, headers=headers),
            client.post("/api/v1/payments", json=payload, headers=headers),
        )
        assert r1.status_code == 202
        assert r2.status_code == 202
        assert r1.json()["id"] == r2.json()["id"]

    async def test_create_payment_short_idempotency_key(self, client: AsyncClient) -> None:
        response = await client.post(
            "/api/v1/payments",
            json={
                "amount": "10.00",
                "currency": "USD",
                "description": "Short key",
                "webhook_url": "https://example.com/webhook",
            },
            headers={"Idempotency-Key": "short", "X-API-Key": API_KEY},
        )
        assert response.status_code == 422

    async def test_create_payment_missing_idempotency_key(self, client: AsyncClient) -> None:
        response = await client.post(
            "/api/v1/payments",
            json={
                "amount": "100.00",
                "currency": "USD",
                "description": "Test",
                "webhook_url": "https://example.com/webhook",
            },
            headers={"X-API-Key": API_KEY},
        )
        assert response.status_code == 422

    async def test_create_payment_invalid_amount(self, client: AsyncClient) -> None:
        response = await client.post(
            "/api/v1/payments",
            json={
                "amount": "-10.00",
                "currency": "USD",
                "description": "Invalid",
                "webhook_url": "https://example.com/webhook",
            },
            headers={"Idempotency-Key": "key-neg-0001", "X-API-Key": API_KEY},
        )
        assert response.status_code == 422

    async def test_create_payment_invalid_currency(self, client: AsyncClient) -> None:
        response = await client.post(
            "/api/v1/payments",
            json={
                "amount": "10.00",
                "currency": "GBP",
                "description": "Invalid currency",
                "webhook_url": "https://example.com/webhook",
            },
            headers={"Idempotency-Key": "key-gbp-0001", "X-API-Key": API_KEY},
        )
        assert response.status_code == 422


class TestGetPayment:
    async def test_get_existing_payment(
        self,
        client: AsyncClient,
        uow: SqlUnitOfWork,
    ) -> None:
        payment = make_payment()
        async with uow:
            await uow.payments.save(payment)
            await uow.commit()

        response = await client.get(
            f"/api/v1/payments/{payment.id}",
            headers={"X-API-Key": API_KEY},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["id"] == str(payment.id)
        assert data["amount"] == "100.00"

    async def test_get_missing_payment(self, client: AsyncClient) -> None:
        response = await client.get(
            f"/api/v1/payments/{uuid.uuid4()}",
            headers={"X-API-Key": API_KEY},
        )
        assert response.status_code == 404


class TestAuthentication:
    async def test_missing_api_key(
        self, session_factory: async_sessionmaker[AsyncSession]
    ) -> None:
        application = create_app()
        application.dependency_overrides[get_uow] = lambda: SqlUnitOfWork(session_factory)
        transport = ASGITransport(app=application)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get(f"/api/v1/payments/{uuid.uuid4()}")
            assert response.status_code == 401

    async def test_invalid_api_key(
        self, session_factory: async_sessionmaker[AsyncSession]
    ) -> None:
        application = create_app()
        application.dependency_overrides[get_uow] = lambda: SqlUnitOfWork(session_factory)
        transport = ASGITransport(app=application)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get(
                f"/api/v1/payments/{uuid.uuid4()}",
                headers={"X-API-Key": "wrong-key-0000000"},
            )
            assert response.status_code == 401
