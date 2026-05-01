import secrets
from typing import Annotated

from fastapi import Depends, Header, HTTPException, status

from src.config import settings
from src.domain.ports import UnitOfWork
from src.infrastructure.database.repositories import SqlUnitOfWork
from src.infrastructure.database.session import async_session_factory

_UNAUTHORIZED = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Invalid or missing API key",
    headers={"WWW-Authenticate": "ApiKey"},
)


async def verify_api_key(x_api_key: Annotated[str | None, Header()] = None) -> str:
    if not x_api_key:
        raise _UNAUTHORIZED
    if not secrets.compare_digest(x_api_key, settings.api_key.get_secret_value()):
        raise _UNAUTHORIZED
    return x_api_key


async def get_uow() -> UnitOfWork:
    return SqlUnitOfWork(async_session_factory)


ApiKeyDep = Annotated[str, Depends(verify_api_key)]
UnitOfWorkDep = Annotated[UnitOfWork, Depends(get_uow)]
