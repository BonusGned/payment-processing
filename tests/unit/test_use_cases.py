import uuid
from decimal import Decimal
from unittest.mock import AsyncMock, patch

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from src.application.dto import CreatePaymentRequest
from src.application.use_cases import (
    CreatePaymentUseCase,
    GetPaymentUseCase,
    ProcessPaymentUseCase,
)
from src.domain.entities import Currency, PaymentStatus
from src.infrastructure.database.models import OutboxModel, PaymentModel
from src.infrastructure.database.repositories import SqlUnitOfWork
from tests.fixtures import make_payment


class TestCreatePaymentUseCase:
    async def test_creates_payment_and_outbox_event(
        self,
        uow: SqlUnitOfWork,
        session_factory: async_sessionmaker[AsyncSession],
    ) -> None:
        use_case = CreatePaymentUseCase(uow)
        request = CreatePaymentRequest(
            amount=Decimal("100.00"),
            currency=Currency.USD,
            description="Test payment",
            webhook_url="https://example.com/webhook",
        )

        result = await use_case.execute(request, "idem-key-1")

        assert result.status == PaymentStatus.PENDING

        async with session_factory() as session:
            row = (
                await session.execute(
                    select(PaymentModel).where(PaymentModel.idempotency_key == "idem-key-1")
                )
            ).scalar_one()
            assert row.amount == Decimal("100.00")
            assert row.currency == Currency.USD.value
            assert row.status == PaymentStatus.PENDING.value

            events = (
                await session.execute(
                    select(OutboxModel).where(OutboxModel.event_type == "payment.created")
                )
            ).scalars().all()
            assert len(events) == 1

    async def test_idempotency_returns_existing(self, uow: SqlUnitOfWork) -> None:
        existing = make_payment(idempotency_key="dup-key")
        async with uow:
            await uow.payments.save(existing)
            await uow.commit()

        use_case = CreatePaymentUseCase(uow)
        request = CreatePaymentRequest(
            amount=Decimal("999.00"),
            currency=Currency.EUR,
            description="Duplicate",
            webhook_url="https://example.com/webhook",
        )

        result = await use_case.execute(request, "dup-key")
        assert result.id == existing.id
        assert result.status == existing.status


class TestGetPaymentUseCase:
    async def test_returns_payment(self, uow: SqlUnitOfWork) -> None:
        payment = make_payment()
        async with uow:
            await uow.payments.save(payment)
            await uow.commit()

        use_case = GetPaymentUseCase(uow)
        result = await use_case.execute(payment.id)

        assert result is not None
        assert result.id == payment.id
        assert result.amount == payment.amount

    async def test_returns_none_for_missing(self, uow: SqlUnitOfWork) -> None:
        use_case = GetPaymentUseCase(uow)
        result = await use_case.execute(uuid.uuid4())
        assert result is None


class TestProcessPaymentUseCase:
    @patch("src.application.use_cases.asyncio.sleep", new_callable=AsyncMock)
    @patch("src.application.use_cases.random.random", return_value=0.5)
    @patch("src.application.use_cases.random.uniform", return_value=2.0)
    async def test_processes_payment_success(
        self,
        _mock_uniform: AsyncMock,
        _mock_random: AsyncMock,
        _mock_sleep: AsyncMock,
        uow: SqlUnitOfWork,
        session_factory: async_sessionmaker[AsyncSession],
    ) -> None:
        payment = make_payment()
        async with uow:
            await uow.payments.save(payment)
            await uow.commit()

        sender = AsyncMock()
        sender.send = AsyncMock(return_value=True)

        use_case = ProcessPaymentUseCase(uow, sender)
        await use_case.execute(payment.id)

        async with session_factory() as session:
            row = await session.get(PaymentModel, payment.id)
            assert row is not None
            assert row.status == PaymentStatus.SUCCEEDED.value
            assert row.processed_at is not None

        sender.send.assert_called_once()

    @patch("src.application.use_cases.asyncio.sleep", new_callable=AsyncMock)
    @patch("src.application.use_cases.random.random", return_value=0.95)
    @patch("src.application.use_cases.random.uniform", return_value=2.0)
    async def test_processes_payment_failure(
        self,
        _mock_uniform: AsyncMock,
        _mock_random: AsyncMock,
        _mock_sleep: AsyncMock,
        uow: SqlUnitOfWork,
        session_factory: async_sessionmaker[AsyncSession],
    ) -> None:
        payment = make_payment()
        async with uow:
            await uow.payments.save(payment)
            await uow.commit()

        sender = AsyncMock()
        sender.send = AsyncMock(return_value=True)

        use_case = ProcessPaymentUseCase(uow, sender)
        await use_case.execute(payment.id)

        async with session_factory() as session:
            row = await session.get(PaymentModel, payment.id)
            assert row is not None
            assert row.status == PaymentStatus.FAILED.value

    @patch("src.application.use_cases.asyncio.sleep", new_callable=AsyncMock)
    @patch("src.application.use_cases.random.random", return_value=0.5)
    @patch("src.application.use_cases.random.uniform", return_value=2.0)
    async def test_webhook_retries_on_failure(
        self,
        _mock_uniform: AsyncMock,
        _mock_random: AsyncMock,
        _mock_sleep: AsyncMock,
        uow: SqlUnitOfWork,
    ) -> None:
        payment = make_payment()
        async with uow:
            await uow.payments.save(payment)
            await uow.commit()

        sender = AsyncMock()
        sender.send = AsyncMock(side_effect=[False, False, True])

        use_case = ProcessPaymentUseCase(uow, sender)
        await use_case.execute(payment.id)

        assert sender.send.call_count == 3

    @patch("src.application.use_cases.asyncio.sleep", new_callable=AsyncMock)
    @patch("src.application.use_cases.random.random", return_value=0.5)
    @patch("src.application.use_cases.random.uniform", return_value=2.0)
    async def test_webhook_all_retries_exhausted(
        self,
        _mock_uniform: AsyncMock,
        _mock_random: AsyncMock,
        _mock_sleep: AsyncMock,
        uow: SqlUnitOfWork,
    ) -> None:
        payment = make_payment()
        async with uow:
            await uow.payments.save(payment)
            await uow.commit()

        sender = AsyncMock()
        sender.send = AsyncMock(return_value=False)

        use_case = ProcessPaymentUseCase(uow, sender)
        await use_case.execute(payment.id)

        assert sender.send.call_count == 3

    async def test_skips_already_processed_payment(self, uow: SqlUnitOfWork) -> None:
        payment = make_payment()
        payment.mark_succeeded()
        async with uow:
            await uow.payments.save(payment)
            await uow.commit()

        sender = AsyncMock()
        use_case = ProcessPaymentUseCase(uow, sender)
        await use_case.execute(payment.id)

        sender.send.assert_not_called()

    async def test_missing_payment_does_nothing(self, uow: SqlUnitOfWork) -> None:
        sender = AsyncMock()
        use_case = ProcessPaymentUseCase(uow, sender)
        await use_case.execute(uuid.uuid4())
        sender.send.assert_not_called()

    @patch("src.application.use_cases.asyncio.sleep", new_callable=AsyncMock)
    @patch("src.application.use_cases.random.random", return_value=0.5)
    @patch("src.application.use_cases.random.uniform", return_value=0.0)
    async def test_concurrent_processing_second_worker_skips(
        self,
        _mock_uniform: AsyncMock,
        _mock_random: AsyncMock,
        _mock_sleep: AsyncMock,
        uow: SqlUnitOfWork,
        session_factory: async_sessionmaker[AsyncSession],
    ) -> None:
        payment = make_payment()
        async with uow:
            await uow.payments.save(payment)
            await uow.commit()

        payment.mark_succeeded()
        async with uow:
            await uow.payments.update_status(payment)
            await uow.commit()

        async with session_factory() as session:
            row = await session.get(PaymentModel, payment.id)
            assert row is not None
            assert row.status == PaymentStatus.SUCCEEDED.value

        sender = AsyncMock()
        sender.send = AsyncMock(return_value=True)
        use_case = ProcessPaymentUseCase(uow, sender)
        await use_case.execute(payment.id)

        sender.send.assert_not_called()
