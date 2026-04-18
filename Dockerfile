FROM python:3.14-slim AS base

COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

WORKDIR /app

ENV UV_COMPILE_BYTECODE=1
ENV UV_LINK_MODE=copy

COPY pyproject.toml uv.lock ./

FROM base AS production

RUN uv sync --frozen --no-dev --no-install-project

COPY alembic.ini .
COPY migrations/ migrations/
COPY src/ src/

RUN uv sync --frozen --no-dev

ENV PATH="/app/.venv/bin:$PATH"

CMD ["uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "8000"]

FROM base AS test

RUN uv sync --frozen --no-install-project

COPY alembic.ini .
COPY migrations/ migrations/
COPY src/ src/
COPY tests/ tests/

RUN uv sync --frozen

ENV PATH="/app/.venv/bin:$PATH"

CMD ["pytest", "-v"]
