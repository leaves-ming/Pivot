from __future__ import annotations

from functools import lru_cache
from typing import Optional, Tuple

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


def _split_csv(value: str) -> list[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env",),
        extra="ignore",
        populate_by_name=True,
    )

    env: str = Field("development", validation_alias="PIVOT_ENV")
    http_addr: Optional[str] = Field(None, validation_alias="PIVOT_HTTP_ADDR")
    python_http_addr: Optional[str] = Field(None, validation_alias="PIVOT_PYTHON_HTTP_ADDR")
    backend_host: str = Field("127.0.0.1", validation_alias="PIVOT_BACKEND_HOST")
    backend_port: int = Field(62611, validation_alias="PIVOT_BACKEND_PORT")
    database_url: Optional[str] = Field(None, validation_alias="DATABASE_URL")

    worker_batch_size: int = Field(10, validation_alias="PIVOT_QUEUE_BATCH_SIZE")
    worker_lease_timeout_seconds: int = Field(
        300,
        validation_alias="PIVOT_WORKER_LEASE_TIMEOUT_SECONDS",
    )
    provider_timeout_seconds: int = Field(60, validation_alias="PIVOT_PROVIDER_TIMEOUT_SECONDS")
    provider_lease_timeout_seconds: int = Field(
        300,
        validation_alias="PIVOT_PROVIDER_LEASE_TIMEOUT_SECONDS",
    )
    agent_worker_poll_interval_seconds: float = Field(
        1.0,
        validation_alias="PIVOT_AGENT_WORKER_POLL_INTERVAL_SECONDS",
    )

    metrics_enabled: bool = Field(True, validation_alias="PIVOT_METRICS_ENABLED")
    otel_endpoint: Optional[str] = Field(None, validation_alias="PIVOT_OTEL_ENDPOINT")
    log_level: str = Field("INFO", validation_alias="PIVOT_LOG_LEVEL")

    secret_key_base64: Optional[str] = Field(None, validation_alias="PIVOT_SECRET_KEY_BASE64")
    secret_manager: str = Field("local_aes_gcm", validation_alias="PIVOT_SECRET_MANAGER")
    external_allow_list_raw: str = Field(
        "api.github.com,open.feishu.cn",
        validation_alias="PIVOT_EXTERNAL_ALLOW_LIST",
    )
    public_link_default_ttl_seconds: int = Field(
        86400,
        validation_alias="PIVOT_PUBLIC_LINK_DEFAULT_TTL_SECONDS",
    )

    asset_store_dir: str = Field(".pivot/assets", validation_alias="PIVOT_ASSET_STORE_DIR")
    max_upload_bytes: int = Field(25 * 1024 * 1024, validation_alias="PIVOT_MAX_UPLOAD_BYTES")
    object_store_backend: str = Field("local", validation_alias="PIVOT_OBJECT_STORE_BACKEND")
    object_store_endpoint: Optional[str] = Field(
        None, validation_alias="PIVOT_OBJECT_STORE_ENDPOINT"
    )
    object_store_bucket: str = Field("pivot-assets", validation_alias="PIVOT_OBJECT_STORE_BUCKET")
    object_store_region: str = Field("us-east-1", validation_alias="PIVOT_OBJECT_STORE_REGION")

    queue_backend: str = Field("postgres", validation_alias="PIVOT_QUEUE_BACKEND")
    rabbitmq_url: Optional[str] = Field(None, validation_alias="PIVOT_RABBITMQ_URL")
    agent_worker_enabled: bool = Field(False, validation_alias="PIVOT_AGENT_WORKER_ENABLED")
    eval_worker_enabled: bool = Field(False, validation_alias="PIVOT_EVAL_WORKER_ENABLED")
    parser_worker_enabled: bool = Field(True, validation_alias="PIVOT_PARSER_WORKER_ENABLED")
    parser_max_workers: int = Field(2, validation_alias="PIVOT_PARSER_MAX_WORKERS")
    parser_sandbox_enabled: bool = Field(True, validation_alias="PIVOT_PARSER_SANDBOX_ENABLED")
    parser_sandbox_network: str = Field(
        "disabled",
        validation_alias="PIVOT_PARSER_SANDBOX_NETWORK",
    )
    parser_sandbox_timeout_seconds: int = Field(
        120,
        validation_alias="PIVOT_PARSER_SANDBOX_TIMEOUT_SECONDS",
    )
    parser_callback_token: Optional[str] = Field(
        None,
        validation_alias="PIVOT_PARSER_CALLBACK_TOKEN",
    )

    backup_dir: str = Field(".pivot/backups", validation_alias="PIVOT_BACKUP_DIR")
    private_model_required: bool = Field(False, validation_alias="PIVOT_PRIVATE_MODEL_REQUIRED")

    @property
    def external_allow_list(self) -> list[str]:
        return _split_csv(self.external_allow_list_raw)

    @property
    def bind_host_port(self) -> Tuple[str, int]:
        configured = self.python_http_addr or self.http_addr
        if configured:
            host, separator, port = configured.rpartition(":")
            if separator and host and port.isdigit():
                return host, int(port)
        return self.backend_host, self.backend_port

    @property
    def public_http_addr(self) -> str:
        host, port = self.bind_host_port
        return f"{host}:{port}"

    @property
    def database_configured(self) -> bool:
        return bool(self.database_url and self.database_url.strip())

    @property
    def rabbitmq_configured(self) -> bool:
        return bool(self.rabbitmq_url and self.rabbitmq_url.strip())

    @property
    def otel_configured(self) -> bool:
        return bool(self.otel_endpoint and self.otel_endpoint.strip())


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


def reset_settings_cache() -> None:
    get_settings.cache_clear()
