from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class WorkerConfig:
    backend_url: str
    worker_id: str
    queue: str
    poll_interval_seconds: float
    request_timeout_seconds: float
    max_attempts: int
    retry_backoff_seconds: float
    log_level: str
    host: str
    port: int
    sandbox_enabled: bool
    sandbox_network: str
    sandbox_timeout_seconds: int
    sandbox_max_file_bytes: int
    callback_token: str | None

    @classmethod
    def from_env(cls) -> "WorkerConfig":
        return cls(
            backend_url=env("PIVOT_BACKEND_URL", "http://127.0.0.1:8080"),
            worker_id=env("PIVOT_PARSER_WORKER_ID", "parser-worker-local"),
            queue=env("PIVOT_PARSER_QUEUE", "default"),
            poll_interval_seconds=env_float("PIVOT_PARSER_POLL_INTERVAL_SECONDS", 5.0),
            request_timeout_seconds=env_float("PIVOT_PARSER_REQUEST_TIMEOUT_SECONDS", 30.0),
            max_attempts=env_int("PIVOT_PARSER_MAX_ATTEMPTS", 3),
            retry_backoff_seconds=env_float("PIVOT_PARSER_RETRY_BACKOFF_SECONDS", 1.0),
            log_level=env("PIVOT_PARSER_LOG_LEVEL", "INFO"),
            host=env("PIVOT_PARSER_HOST", "127.0.0.1"),
            port=env_int("PIVOT_PARSER_PORT", 8090),
            sandbox_enabled=env_bool("PIVOT_PARSER_SANDBOX_ENABLED", True),
            sandbox_network=env("PIVOT_PARSER_SANDBOX_NETWORK", "disabled"),
            sandbox_timeout_seconds=env_int("PIVOT_PARSER_SANDBOX_TIMEOUT_SECONDS", 120),
            sandbox_max_file_bytes=env_int("PIVOT_PARSER_SANDBOX_MAX_FILE_BYTES", 26214400),
            callback_token=env_optional("PIVOT_PARSER_CALLBACK_TOKEN"),
        )


def env(name: str, default: str) -> str:
    value = os.getenv(name)
    if value is None or value.strip() == "":
        return default
    return value.strip()


def env_optional(name: str) -> str | None:
    value = os.getenv(name)
    if value is None or value.strip() == "":
        return None
    return value.strip()


def env_int(name: str, default: int) -> int:
    value = os.getenv(name)
    if value is None or value.strip() == "":
        return default
    return int(value)


def env_float(name: str, default: float) -> float:
    value = os.getenv(name)
    if value is None or value.strip() == "":
        return default
    return float(value)


def env_bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None or value.strip() == "":
        return default
    return value.strip().lower() in {"1", "true", "yes"}
