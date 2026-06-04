from __future__ import annotations

import logging
import time
from collections.abc import Callable
from typing import TypeVar

from .client import BackendClient
from .config import WorkerConfig
from .parsers import ParserError, parse_file
from .schemas import ParseResult, ParserJob, WorkerRunResult

T = TypeVar("T")

logger = logging.getLogger(__name__)


class ParserWorkerService:
    def __init__(self, config: WorkerConfig, client: BackendClient | None = None) -> None:
        self.config = config
        self.client = client or BackendClient(config)

    def run_once(self) -> WorkerRunResult:
        job = self._retry(self.client.claim_parse_job)
        if job is None:
            logger.info("no parser job available", extra={"queue": self.config.queue})
            return WorkerRunResult(claimed=False)

        logger.info("claimed parser job", extra={"job_id": job.id, "tenant_id": job.tenant_id})
        try:
            self._retry(lambda: self.client.heartbeat(job.id))
            result = self.parse_job(job)
            self._retry(lambda: self.client.upload_parse_result(job.id, result))
            logger.info("uploaded parser result", extra={"job_id": job.id, "status": result.status})
            return WorkerRunResult(claimed=True, job_id=job.id, result=result)
        except Exception as error:
            message = str(error)
            logger.exception("parser job failed", extra={"job_id": job.id})
            self._retry(lambda: self.client.fail_parse_job(job.id, message))
            return WorkerRunResult(claimed=True, job_id=job.id, error_message=message)

    def parse_job(self, job: ParserJob) -> ParseResult:
        result = parse_file(
            path=source_path(job.input_asset.storage_uri),
            mime_type=job.input_asset.mime_type,
        )
        return result.model_copy(
            update={
                "job_id": job.id,
                "tenant_id": job.tenant_id,
                "document_id": job.document_id,
            }
        )

    def run_forever(self) -> None:
        while True:
            self.run_once()
            time.sleep(self.config.poll_interval_seconds)

    def _retry(self, operation: Callable[[], T]) -> T:
        attempts = max(1, self.config.max_attempts)
        last_error: Exception | None = None
        for attempt in range(1, attempts + 1):
            try:
                return operation()
            except ParserError:
                raise
            except Exception as error:
                last_error = error
                if attempt == attempts:
                    break
                sleep_seconds = self.config.retry_backoff_seconds * attempt
                logger.warning(
                    "retrying parser worker operation",
                    extra={"attempt": attempt, "sleep_seconds": sleep_seconds},
                )
                time.sleep(sleep_seconds)

        if last_error is None:
            raise RuntimeError("retry operation failed without an error")
        raise last_error


def source_path(storage_uri: str):
    from .parsers import path_from_uri

    return path_from_uri(storage_uri)
