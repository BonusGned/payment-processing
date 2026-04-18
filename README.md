# Payment Processing Service

Async payment processing microservice with outbox pattern, idempotency guarantees, and webhook delivery.

## Architecture

```
src/
├── domain/          # Entities, enums, ports (ABC interfaces)
├── application/     # DTOs, use cases
├── infrastructure/  # DB, messaging (RabbitMQ), webhook (HTTP)
└── api/             # FastAPI routes, auth, DI
```

**Patterns**: Hexagonal Architecture, Outbox Pattern, Unit of Work, Repository.

## Stack

- **FastAPI** + Pydantic v2 — API layer
- **SQLAlchemy 2.0** async — ORM
- **PostgreSQL** — persistence
- **RabbitMQ** (FastStream) — message broker
- **Alembic** — migrations
- **Docker Compose** — orchestration

## Quick Start

1. Copy environment variables:
```bash
cp .env.example .env
```

2. (Optional) Edit `.env` to customize configuration

3. Start services:
```bash
docker compose up --build -d
```

Services:
- API: http://localhost:8000
- RabbitMQ Management: http://localhost:15672 (guest/guest)

### Environment Variables

All environment variables have default values. You can override them by creating a `.env` file:

- `POSTGRES_DB` - PostgreSQL database name (default: `payments`)
- `POSTGRES_USER` - PostgreSQL user (default: `postgres`)
- `POSTGRES_PASSWORD` - PostgreSQL password (default: `postgres`)
- `POSTGRES_PORT` - PostgreSQL port (default: `5432`)
- `RABBITMQ_USER` - RabbitMQ user (default: `guest`)
- `RABBITMQ_PASSWORD` - RabbitMQ password (default: `guest`)
- `RABBITMQ_PORT` - RabbitMQ port (default: `5672`)
- `RABBITMQ_MANAGEMENT_PORT` - RabbitMQ management UI port (default: `15672`)
- `DATABASE_URL` - Full database connection string
- `RABBITMQ_URL` - Full RabbitMQ connection string
- `API_KEY` - API authentication key (default: `secret-api-key`)
- `API_PORT` - API service port (default: `8000`)
- `TEST_DATABASE_URL` - Test database connection string

## API

All endpoints require `X-API-Key` header (default: `secret-api-key`).

### Create Payment

```bash
curl -X POST http://localhost:8000/api/v1/payments \
  -H "Content-Type: application/json" \
  -H "X-API-Key: secret-api-key" \
  -H "Idempotency-Key: unique-key-123" \
  -d '{
    "amount": "100.00",
    "currency": "USD",
    "description": "Order #42",
    "metadata": {"order_id": "42"},
    "webhook_url": "https://example.com/webhook"
  }'
```

Response `202 Accepted`:
```json
{
  "id": "550e8400-e29b-41d4-a716-446655440000",
  "status": "pending",
  "created_at": "2026-04-15T12:00:00Z"
}
```

### Get Payment

```bash
curl http://localhost:8000/api/v1/payments/{payment_id} \
  -H "X-API-Key: secret-api-key"
```

## Processing Flow

1. API saves payment + outbox event in **one transaction** (outbox pattern)
2. Outbox relay polls DB, publishes to RabbitMQ queue `payments.new`
3. Consumer processes payment (2–5 sec delay, 90% success rate)
4. Consumer updates status in DB, sends webhook
5. Webhook retries: 3 attempts with exponential backoff (1s, 2s, 4s)
6. Failed messages after 3 RabbitMQ attempts go to DLQ (`payments.dlq`)

## Tests

```bash
uv sync --group dev
uv run pytest -v
```

## OpenAPI Docs

http://localhost:8000/docs
