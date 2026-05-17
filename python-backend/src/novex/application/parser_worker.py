from __future__ import annotations

import hashlib
from typing import Any

from pivot.api.errors import ApiError
from pivot.domain.parser_worker import (
    ClaimedParserJob,
    ClaimParserJobRequest,
    FailParserJobRequest,
    ParseJobRecord,
    ParserJobAck,
    ParserJobAsset,
    PreparedChunk,
    SysParserJobRecord,
    TextBlock,
    UploadParserResultRequest,
)
from pivot.infrastructure.repositories.parser_worker import (
    DEAD_LETTER,
    FAILED,
    PARSER_JOB_TYPE,
    QUEUED,
    SUCCEEDED,
    ParserWorkerRepository,
)


class ParserWorkerApplicationService:
    def __init__(self, repository: ParserWorkerRepository) -> None:
        self.repository = repository

    async def claim(self, request: ClaimParserJobRequest) -> ClaimedParserJob | None:
        if request.job_type != PARSER_JOB_TYPE:
            return None
        job = await self.repository.claim_job(
            worker_id=_required_text(request.worker_id, "worker_id"),
            queue=request.queue or "default",
            job_type=request.job_type,
        )
        if job is None:
            return None
        return await self._claimed_job_from_record(job)

    async def heartbeat(self, job_id: str, worker_id: str) -> ParserJobAck:
        job = await self.repository.heartbeat(
            job_id=job_id,
            worker_id=_required_text(worker_id, "worker_id"),
        )
        if job is None:
            raise _not_found()
        return ParserJobAck(
            job_id=job.id,
            parse_job_id=_payload_string(job.payload, "parse_job_id"),
            status="running",
        )

    async def upload_result(
        self,
        job_id: str,
        request: UploadParserResultRequest,
    ) -> ParserJobAck:
        worker_id = _required_text(request.worker_id, "worker_id")
        job = await self.repository.running_job(job_id=job_id, worker_id=worker_id)
        if job is None:
            raise _not_found()

        parse_job_id = _payload_string(job.payload, "parse_job_id")
        parse_job = await self._parse_job(parse_job_id)
        result = request.result
        _validate_result_scope(result.tenant_id, result.document_id, parse_job)

        result_payload = result.model_dump(mode="json")
        parse_status = SUCCEEDED if result.status == SUCCEEDED else FAILED
        output_asset_id = await self.repository.insert_result_asset(
            tenant_id=parse_job.tenant_id,
            document_id=parse_job.document_id,
            parse_job_id=parse_job.id,
            parser_type=parse_job.parser_type,
            result_payload=result_payload,
            result_status=result.status,
        )
        await self.repository.mark_parse_result(
            parse_job_id=parse_job.id,
            output_asset_id=output_asset_id,
            status=parse_status,
            error_message=result.error_message,
        )
        await self.repository.mark_document_parse_status(
            document_id=parse_job.document_id,
            status="parsed" if parse_status == SUCCEEDED else "parse_failed",
        )
        if parse_status == SUCCEEDED:
            chunks = _prepare_chunks(result.blocks, result.text)
            result_payload[
                "knowledge_ingest"
            ] = await self.repository.replace_document_chunks_and_embeddings(
                tenant_id=parse_job.tenant_id,
                document_id=parse_job.document_id,
                parse_job_id=parse_job.id,
                parser_type=parse_job.parser_type,
                warnings=result.warnings,
                chunks=chunks,
            )
        await self.repository.complete_sys_job(
            job_id=job_id,
            worker_id=worker_id,
            result_payload=result_payload,
        )
        return ParserJobAck(
            job_id=job.id,
            parse_job_id=parse_job.id,
            status=parse_status,
            output_asset_id=output_asset_id,
        )

    async def fail(self, job_id: str, request: FailParserJobRequest) -> ParserJobAck:
        worker_id = _required_text(request.worker_id, "worker_id")
        job = await self.repository.running_job(job_id=job_id, worker_id=worker_id)
        if job is None:
            raise _not_found()

        parse_job_id = _payload_string(job.payload, "parse_job_id")
        retryable = request.retryable if request.retryable is not None else True
        should_retry = retryable and job.retry_count + 1 < job.max_retries
        next_job_status = QUEUED if should_retry else DEAD_LETTER
        next_parse_status = QUEUED if should_retry else FAILED

        await self.repository.mark_parse_failed(
            parse_job_id=parse_job_id,
            status=next_parse_status,
            error_message=_required_text(request.error_message, "error_message"),
        )
        await self.repository.mark_sys_job_failed(
            job_id=job_id,
            worker_id=worker_id,
            status=next_job_status,
            error_message=request.error_message,
        )
        if not should_retry:
            await self.repository.insert_dead_letter(
                job_id=job_id,
                reason=request.error_message,
            )
        return ParserJobAck(
            job_id=job.id,
            parse_job_id=parse_job_id,
            status=next_job_status,
        )

    async def _claimed_job_from_record(self, job: SysParserJobRecord) -> ClaimedParserJob:
        parse_job_id = _payload_string(job.payload, "parse_job_id")
        parse_job = await self._parse_job(parse_job_id)
        input_asset = _payload_object(job.payload, "input_asset")
        return ClaimedParserJob(
            id=job.id,
            tenant_id=job.tenant_id,
            document_id=parse_job.document_id,
            input_asset=ParserJobAsset(
                id=_payload_string(input_asset, "id"),
                storage_uri=_payload_string(input_asset, "storage_uri"),
                mime_type=_payload_optional_string(input_asset, "mime_type"),
                filename=_payload_optional_string(input_asset, "filename"),
                size_bytes=_payload_optional_int(input_asset, "size_bytes"),
            ),
            parser_type=parse_job.parser_type,
            payload=job.payload,
        )

    async def _parse_job(self, parse_job_id: str) -> ParseJobRecord:
        parse_job = await self.repository.parse_job(parse_job_id)
        if parse_job is None:
            raise _not_found()
        return parse_job


def _validate_result_scope(
    tenant_id: str | None,
    document_id: str | None,
    parse_job: ParseJobRecord,
) -> None:
    if tenant_id is not None and tenant_id != parse_job.tenant_id:
        raise _invalid("parser result tenant_id does not match parse job")
    if document_id is not None and document_id != parse_job.document_id:
        raise _invalid("parser result document_id does not match parse job")


def _payload_string(payload: dict[str, Any], field: str) -> str:
    value = payload.get(field)
    if not isinstance(value, str) or not value:
        raise _invalid(f"{field} is missing")
    return value


def _payload_optional_string(payload: dict[str, Any], field: str) -> str | None:
    value = payload.get(field)
    return value if isinstance(value, str) else None


def _payload_optional_int(payload: dict[str, Any], field: str) -> int | None:
    value = payload.get(field)
    return value if isinstance(value, int) else None


def _payload_object(payload: dict[str, Any], field: str) -> dict[str, Any]:
    value = payload.get(field)
    if not isinstance(value, dict):
        raise _invalid(f"{field} is missing")
    return value


def _required_text(value: str, field: str) -> str:
    stripped = value.strip()
    if not stripped:
        raise _invalid(f"{field} is required")
    return stripped


def _prepare_chunks(blocks: list[TextBlock], text: str) -> list[PreparedChunk]:
    candidates = _chunk_candidates(blocks, text)
    chunks: list[PreparedChunk] = []
    seen_hashes: set[str] = set()
    for candidate in candidates:
        content = candidate["content"].strip()
        if not content:
            continue
        chunk_hash = hashlib.sha256(content.encode("utf-8")).hexdigest()
        if chunk_hash in seen_hashes:
            continue
        seen_hashes.add(chunk_hash)
        chunks.append(
            PreparedChunk(
                chunk_index=len(chunks),
                content=content,
                token_count=max(len(content.split()), 1),
                page_no=_payload_optional_int(candidate, "page_no"),
                bbox=_bbox(candidate.get("bbox")),
                section_path=_optional_string(candidate.get("section_path")),
                hash=chunk_hash,
                metadata={
                    "source": "python_parser_worker",
                    "block_index": candidate.get("block_index"),
                    "parser_chunk_strategy": "block_or_paragraph_v1",
                    **_metadata(candidate.get("metadata")),
                },
            )
        )
    return chunks


def _chunk_candidates(blocks: list[TextBlock], text: str) -> list[dict[str, Any]]:
    if blocks:
        return [
            {
                "content": block.text,
                "page_no": block.page_no,
                "bbox": block.bbox,
                "section_path": block.section_path,
                "block_index": block.index,
                "metadata": block.metadata,
            }
            for block in blocks
        ]
    paragraphs = [paragraph.strip() for paragraph in text.split("\n\n") if paragraph.strip()]
    if not paragraphs and text.strip():
        paragraphs = [text.strip()]
    return [
        {
            "content": paragraph,
            "block_index": index,
            "metadata": {},
        }
        for index, paragraph in enumerate(paragraphs)
    ]


def _bbox(value: object) -> dict[str, float] | None:
    if not isinstance(value, dict):
        return None
    parsed: dict[str, float] = {}
    for key, coordinate in value.items():
        if isinstance(key, str) and isinstance(coordinate, (int, float)):
            parsed[key] = float(coordinate)
    return parsed or None


def _metadata(value: object) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _optional_string(value: object) -> str | None:
    return value if isinstance(value, str) and value else None


def _not_found() -> ApiError:
    return ApiError.not_found("parser_job_not_found", "parser job was not found")


def _invalid(message: str) -> ApiError:
    return ApiError.bad_request("invalid_parser_job", message)
