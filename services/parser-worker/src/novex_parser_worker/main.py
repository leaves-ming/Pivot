from __future__ import annotations

import logging
from typing import Union

from fastapi import FastAPI, HTTPException

from .config import WorkerConfig
from .parsers import ParserError, UnsupportedDocumentError, parse_request
from .schemas import ParseRequest, ParseResult, WorkerRunResult
from .service import ParserWorkerService

config = WorkerConfig.from_env()
logging.basicConfig(
    level=getattr(logging, config.log_level.upper(), logging.INFO),
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)

app = FastAPI(title="Pivot Parser Worker")
worker_service = ParserWorkerService(config)


@app.get("/health")
def health() -> dict[str, Union[str, int]]:
    return {
        "status": "ok",
        "service": "pivot-parser-worker",
        "worker_id": config.worker_id,
        "queue": config.queue,
        "port": config.port,
    }


@app.get("/config")
def runtime_config() -> dict[str, Union[str, int, float]]:
    return {
        "backend_url": config.backend_url,
        "worker_id": config.worker_id,
        "queue": config.queue,
        "poll_interval_seconds": config.poll_interval_seconds,
        "request_timeout_seconds": config.request_timeout_seconds,
        "max_attempts": config.max_attempts,
        "retry_backoff_seconds": config.retry_backoff_seconds,
        "log_level": config.log_level,
    }


@app.post("/parse")
def parse_document(request: ParseRequest) -> ParseResult:
    try:
        return parse_request(request)
    except UnsupportedDocumentError as error:
        raise HTTPException(status_code=415, detail=str(error)) from error
    except ParserError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@app.post("/jobs/run-once")
def run_once() -> WorkerRunResult:
    return worker_service.run_once()


def main() -> None:
    import uvicorn

    uvicorn.run(app, host=config.host, port=config.port)
