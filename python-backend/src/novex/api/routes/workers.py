from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Header, Request
from sqlalchemy.ext.asyncio import AsyncSession

from pivot.api.deps import request_transaction
from pivot.api.envelope import api_envelope
from pivot.api.errors import ApiError
from pivot.application.parser_worker import ParserWorkerApplicationService
from pivot.domain.parser_worker import (
    ClaimParserJobRequest,
    FailParserJobRequest,
    UploadParserResultRequest,
    WorkerIdRequest,
)
from pivot.infrastructure.repositories.parser_worker import ParserWorkerRepository

router = APIRouter()


async def require_parser_callback_token(
    request: Request,
    token: Annotated[str | None, Header(alias="x-pivot-parser-token")] = None,
) -> None:
    configured = request.app.state.settings.parser_callback_token
    if not configured:
        return
    if token != configured:
        raise ApiError.permission_denied("invalid parser callback token")


@router.post(
    "/api/workers/parser/jobs/claim",
    dependencies=[Depends(require_parser_callback_token)],
)
async def worker_claim_parser_job(
    claim_request: ClaimParserJobRequest,
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    job = await _service(session).claim(claim_request)
    return api_envelope(job.model_dump() if job is not None else None)


@router.post(
    "/api/workers/parser/jobs/{job_id}/heartbeat",
    dependencies=[Depends(require_parser_callback_token)],
)
async def worker_parser_job_heartbeat(
    job_id: str,
    heartbeat_request: WorkerIdRequest,
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    ack = await _service(session).heartbeat(job_id, heartbeat_request.worker_id)
    return api_envelope(ack.model_dump())


@router.post(
    "/api/workers/parser/jobs/{job_id}/result",
    dependencies=[Depends(require_parser_callback_token)],
)
async def worker_upload_parser_result(
    job_id: str,
    upload_request: UploadParserResultRequest,
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    ack = await _service(session).upload_result(job_id, upload_request)
    return api_envelope(ack.model_dump())


@router.post(
    "/api/workers/parser/jobs/{job_id}/fail",
    dependencies=[Depends(require_parser_callback_token)],
)
async def worker_fail_parser_job(
    job_id: str,
    fail_request: FailParserJobRequest,
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    ack = await _service(session).fail(job_id, fail_request)
    return api_envelope(ack.model_dump())


def _service(session: AsyncSession) -> ParserWorkerApplicationService:
    return ParserWorkerApplicationService(ParserWorkerRepository(session))
