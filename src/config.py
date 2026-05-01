from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/payments"
    rabbitmq_url: str = "amqp://guest:guest@localhost:5672/"
    api_key: SecretStr = Field(min_length=16)
    outbox_poll_interval: float = 1.0
    outbox_batch_size: int = 50
    db_pool_size: int = 10
    db_max_overflow: int = 10
    db_pool_recycle: int = 300
    max_webhook_retries: int = 3
    allow_private_webhook_hosts: bool = False


settings = Settings()
