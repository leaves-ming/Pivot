from __future__ import annotations

import json
from typing import Any, Mapping, Optional

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from pivot.domain.parser_worker import (
    ParseJobRecord,
    PreparedChunk,
    SysParserJobRecord,
)
from pivot.infrastructure.repositories.base import json_object

PARSER_JOB_TYPE = "parser_job"
RUNNING = "running"
QUEUED = "queued"
SUCCEEDED = "succeeded"
FAILED = "failed"
DEAD_LETTER = "dead_letter"
RETRY_AFTER_SECONDS = 30


class ParserWorkerRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def claim_job(
        self,
        *,
        worker_id: str,
        queue: str,
        job_type: str,
    ) -> Optional[SysParserJobRecord]:
        if job_type != PARSER_JOB_TYPE:
            return None
        result = await self.session.execute(
            text(
                """
                UPDATE sys_job
                SET status = :running_status,
                    locked_by = :worker_id,
                    locked_at = now(),
                    heartbeat_at = now(),
                    updated_at = now()
                WHERE id = (
                    SELECT id
                    FROM sys_job
                    WHERE job_type = :job_type
                      AND queue = :queue
                      AND status = :queued_status
                      AND run_after <= now()
                    ORDER BY priority DESC, created_at ASC
                    FOR UPDATE SKIP LOCKED
                    LIMIT 1
                )
                RETURNING
                    id::text AS id,
                    tenant_id::text AS tenant_id,
                    retry_count,
                    max_retries,
                    payload
                """
            ),
            {
                "worker_id": worker_id,
                "queue": queue,
                "job_type": PARSER_JOB_TYPE,
                "running_status": RUNNING,
                "queued_status": QUEUED,
            },
        )
        row = result.mappings().first()
        return _sys_job_from_row(row) if row is not None else None

    async def heartbeat(self, *, job_id: str, worker_id: str) -> SysParserJobRecord | None:
        result = await self.session.execute(
            text(
                """
                UPDATE sys_job
                SET heartbeat_at = now(), updated_at = now()
                WHERE id = CAST(:job_id AS uuid)
                  AND status = :running_status
                  AND locked_by = :worker_id
                RETURNING
                    id::text AS id,
                    tenant_id::text AS tenant_id,
                    retry_count,
                    max_retries,
                    payload
                """
            ),
            {
                "job_id": job_id,
                "worker_id": worker_id,
                "running_status": RUNNING,
            },
        )
        row = result.mappings().first()
        return _sys_job_from_row(row) if row is not None else None

    async def running_job(self, *, job_id: str, worker_id: str) -> SysParserJobRecord | None:
        result = await self.session.execute(
            text(
                """
                SELECT
                    id::text AS id,
                    tenant_id::text AS tenant_id,
                    retry_count,
                    max_retries,
                    payload
                FROM sys_job
                WHERE id = CAST(:job_id AS uuid)
                  AND status = :running_status
                  AND locked_by = :worker_id
                """
            ),
            {
                "job_id": job_id,
                "worker_id": worker_id,
                "running_status": RUNNING,
            },
        )
        row = result.mappings().first()
        return _sys_job_from_row(row) if row is not None else None

    async def parse_job(self, parse_job_id: str) -> ParseJobRecord | None:
        result = await self.session.execute(
            text(
                """
                SELECT
                    parse_job.id::text AS id,
                    parse_job.tenant_id::text AS tenant_id,
                    parse_job.document_id::text AS document_id,
                    parse_job.parser_type
                FROM ai_parse_job parse_job
                JOIN ai_document document
                    ON document.id = parse_job.document_id
                   AND document.tenant_id = parse_job.tenant_id
                WHERE parse_job.id = CAST(:parse_job_id AS uuid)
                """
            ),
            {"parse_job_id": parse_job_id},
        )
        row = result.mappings().first()
        return ParseJobRecord.model_validate(dict(row)) if row is not None else None

    async def insert_result_asset(
        self,
        *,
        tenant_id: str,
        document_id: str,
        parse_job_id: str,
        parser_type: str,
        result_payload: dict[str, Any],
        result_status: str,
    ) -> str:
        result_json = json.dumps(result_payload)
        db_result = await self.session.execute(
            text(
                """
                INSERT INTO ai_document_asset (
                    tenant_id,
                    document_id,
                    asset_type,
                    storage_uri,
                    mime_type,
                    size_bytes,
                    metadata
                )
                VALUES (
                    CAST(:tenant_id AS uuid),
                    CAST(:document_id AS uuid),
                    'parsed',
                    :storage_uri,
                    'application/json',
                    :size_bytes,
                    CAST(:metadata AS jsonb)
                )
                RETURNING id::text
                """
            ),
            {
                "tenant_id": tenant_id,
                "document_id": document_id,
                "storage_uri": f"parser-result://{parse_job_id}",
                "size_bytes": len(result_json.encode("utf-8")),
                "metadata": json.dumps(
                    {
                        "source": "python_parser_worker",
                        "parse_job_id": parse_job_id,
                        "parser_type": parser_type,
                        "result_status": result_status,
                        "result": result_payload,
                    }
                ),
            },
        )
        value = db_result.scalar_one_or_none()
        if value is None:
            raise ValueError("parser result asset insert did not return id")
        return str(value)

    async def mark_parse_result(
        self,
        *,
        parse_job_id: str,
        output_asset_id: str,
        status: str,
        error_message: str | None,
    ) -> None:
        await self.session.execute(
            text(
                """
                UPDATE ai_parse_job
                SET status = :status,
                    output_asset_id = CAST(:output_asset_id AS uuid),
                    error_message = :error_message,
                    updated_at = now()
                WHERE id = CAST(:parse_job_id AS uuid)
                """
            ),
            {
                "parse_job_id": parse_job_id,
                "output_asset_id": output_asset_id,
                "status": status,
                "error_message": error_message,
            },
        )

    async def mark_document_parse_status(self, *, document_id: str, status: str) -> None:
        await self.session.execute(
            text(
                """
                UPDATE ai_document
                SET status = :status, updated_at = now()
                WHERE id = CAST(:document_id AS uuid)
                """
            ),
            {"document_id": document_id, "status": status},
        )

    async def complete_sys_job(
        self,
        *,
        job_id: str,
        worker_id: str,
        result_payload: dict[str, Any],
    ) -> None:
        await self.session.execute(
            text(
                """
                UPDATE sys_job
                SET status = :status,
                    result = CAST(:result_payload AS jsonb),
                    completed_at = now(),
                    locked_by = NULL,
                    locked_at = NULL,
                    updated_at = now()
                WHERE id = CAST(:job_id AS uuid)
                  AND locked_by = :worker_id
                """
            ),
            {
                "job_id": job_id,
                "worker_id": worker_id,
                "status": SUCCEEDED,
                "result_payload": json.dumps(result_payload),
            },
        )

    async def replace_document_chunks_and_embeddings(
        self,
        *,
        tenant_id: str,
        document_id: str,
        parse_job_id: str,
        parser_type: str,
        warnings: list[str],
        chunks: list[PreparedChunk],
    ) -> dict[str, Any]:
        await self.session.execute(
            text(
                """
                DELETE FROM ai_chunk
                WHERE tenant_id = CAST(:tenant_id AS uuid)
                  AND document_id = CAST(:document_id AS uuid)
                """
            ),
            {"tenant_id": tenant_id, "document_id": document_id},
        )

        inserted_chunks: list[dict[str, Any]] = []
        for chunk in chunks:
            result = await self.session.execute(
                text(
                    """
                    INSERT INTO ai_chunk (
                        tenant_id,
                        dataset_id,
                        document_id,
                        chunk_index,
                        content,
                        token_count,
                        page_no,
                        bbox,
                        section_path,
                        hash,
                        metadata
                    )
                    SELECT
                        CAST(:tenant_id AS uuid),
                        document.dataset_id,
                        document.id,
                        :chunk_index,
                        :content,
                        :token_count,
                        :page_no,
                        CAST(:bbox AS jsonb),
                        :section_path,
                        :hash,
                        CAST(:metadata AS jsonb)
                    FROM ai_document document
                    WHERE document.tenant_id = CAST(:tenant_id AS uuid)
                      AND document.id = CAST(:document_id AS uuid)
                    RETURNING
                        id::text AS id,
                        dataset_id::text AS dataset_id,
                        document_id::text AS document_id,
                        chunk_index,
                        token_count,
                        page_no,
                        section_path,
                        hash
                    """
                ),
                {
                    "tenant_id": tenant_id,
                    "document_id": document_id,
                    "chunk_index": chunk.chunk_index,
                    "content": chunk.content,
                    "token_count": chunk.token_count,
                    "page_no": chunk.page_no,
                    "bbox": json.dumps(chunk.bbox) if chunk.bbox is not None else None,
                    "section_path": chunk.section_path,
                    "hash": chunk.hash,
                    "metadata": json.dumps(
                        {
                            **chunk.metadata,
                            "parse_job_id": parse_job_id,
                            "parser_type": parser_type,
                        }
                    ),
                },
            )
            row = result.mappings().first()
            if row is not None:
                inserted_chunks.append(dict(row))

        embedding_summary = await self._insert_deterministic_embeddings(
            tenant_id=tenant_id,
            chunks=inserted_chunks,
        )
        status = (
            "embedded"
            if embedding_summary["embedding_count"]
            else ("chunked" if inserted_chunks else "empty")
        )
        summary = {
            "status": status,
            "parser_type": parser_type,
            "parse_job_id": parse_job_id,
            "chunk_count": len(inserted_chunks),
            "embedding_count": embedding_summary["embedding_count"],
            "embedding_error": embedding_summary["embedding_error"],
            "warnings": warnings,
            "strategy": "block_or_paragraph_v1",
        }
        await self.session.execute(
            text(
                """
                UPDATE ai_document
                SET status = :status,
                    metadata = metadata || CAST(:metadata AS jsonb),
                    updated_at = now()
                WHERE tenant_id = CAST(:tenant_id AS uuid)
                  AND id = CAST(:document_id AS uuid)
                """
            ),
            {
                "tenant_id": tenant_id,
                "document_id": document_id,
                "status": status,
                "metadata": json.dumps({"knowledge_ingest": summary}),
            },
        )
        return summary

    async def _insert_deterministic_embeddings(
        self,
        *,
        tenant_id: str,
        chunks: list[dict[str, Any]],
    ) -> dict[str, Any]:
        if not chunks:
            return {"embedding_count": 0, "embedding_error": None}
        route_result = await self.session.execute(
            text(
                """
                SELECT
                    provider.provider_type,
                    deployment.id::text AS deployment_id,
                    profile.id::text AS model_profile_id,
                    profile.model_name,
                    profile.embedding_spec
                FROM ai_model_route route
                JOIN ai_model_profile profile ON profile.id = route.model_profile_id
                JOIN ai_model_deployment deployment ON deployment.id = profile.deployment_id
                JOIN ai_model_provider provider ON provider.id = deployment.provider_id
                WHERE route.tenant_id = CAST(:tenant_id AS uuid)
                  AND route.task = 'rag.embedding'
                  AND route.model_kind = 'embedding'
                  AND route.enabled = true
                  AND profile.enabled = true
                  AND deployment.enabled = true
                  AND provider.enabled = true
                ORDER BY route.priority ASC, route.created_at DESC
                LIMIT 1
                """
            ),
            {"tenant_id": tenant_id},
        )
        route = route_result.mappings().first()
        if route is None:
            return {"embedding_count": 0, "embedding_error": "embedding route was not found"}
        embedding_spec = json_object(route.get("embedding_spec"))
        dimension = int(embedding_spec.get("dimension") or 0)
        if dimension <= 0:
            return {"embedding_count": 0, "embedding_error": "embedding dimension is invalid"}
        collection_result = await self.session.execute(
            text(
                """
                SELECT
                    id::text AS id,
                    collection_name,
                    dimension,
                    metric_type
                FROM ai_vector_collection
                WHERE tenant_id = CAST(:tenant_id AS uuid)
                  AND model_profile_id = CAST(:model_profile_id AS uuid)
                  AND status = 'active'
                ORDER BY created_at DESC
                LIMIT 1
                """
            ),
            {"tenant_id": tenant_id, "model_profile_id": str(route["model_profile_id"])},
        )
        collection = collection_result.mappings().first()
        if collection is None:
            return {"embedding_count": 0, "embedding_error": "vector collection was not found"}
        if int(collection["dimension"]) != dimension:
            return {"embedding_count": 0, "embedding_error": "embedding dimension mismatch"}

        embedding_count = 0
        for chunk in chunks:
            chunk_id = str(chunk["id"])
            await self.session.execute(
                text(
                    """
                    INSERT INTO ai_embedding (
                        tenant_id,
                        chunk_id,
                        vector_collection_id,
                        model_profile_id,
                        dimension,
                        distance_metric,
                        normalized,
                        vector_id,
                        metadata
                    )
                    VALUES (
                        CAST(:tenant_id AS uuid),
                        CAST(:chunk_id AS uuid),
                        CAST(:vector_collection_id AS uuid),
                        CAST(:model_profile_id AS uuid),
                        :dimension,
                        :distance_metric,
                        :normalized,
                        :vector_id,
                        CAST(:metadata AS jsonb)
                    )
                    ON CONFLICT (chunk_id, model_profile_id)
                    DO UPDATE SET
                        vector_collection_id = EXCLUDED.vector_collection_id,
                        dimension = EXCLUDED.dimension,
                        distance_metric = EXCLUDED.distance_metric,
                        normalized = EXCLUDED.normalized,
                        vector_id = EXCLUDED.vector_id,
                        metadata = EXCLUDED.metadata
                    """
                ),
                {
                    "tenant_id": tenant_id,
                    "chunk_id": chunk_id,
                    "vector_collection_id": str(collection["id"]),
                    "model_profile_id": str(route["model_profile_id"]),
                    "dimension": dimension,
                    "distance_metric": str(
                        embedding_spec.get("distance_metric") or collection["metric_type"]
                    ),
                    "normalized": bool(embedding_spec.get("normalize") or False),
                    "vector_id": f"python://embedding/{chunk_id}/{route['model_profile_id']}",
                    "metadata": json.dumps(
                        {
                            "adapter": "python-deterministic-embedding",
                            "chunk_hash": chunk.get("hash"),
                            "chunk_index": chunk.get("chunk_index"),
                            "token_count": chunk.get("token_count"),
                            "model_route": {
                                "task": "rag.embedding",
                                "kind": "embedding",
                                "provider_type": str(route["provider_type"]),
                                "deployment_id": str(route["deployment_id"]),
                                "model_profile_id": str(route["model_profile_id"]),
                                "model_name": str(route["model_name"]),
                            },
                            "vector_collection": {
                                "id": str(collection["id"]),
                                "collection_name": str(collection["collection_name"]),
                                "metric_type": str(collection["metric_type"]),
                            },
                            "milvus_status": "not_configured",
                        }
                    ),
                },
            )
            embedding_count += 1
        return {"embedding_count": embedding_count, "embedding_error": None}

    async def mark_parse_failed(
        self,
        *,
        parse_job_id: str,
        status: str,
        error_message: str,
    ) -> None:
        await self.session.execute(
            text(
                """
                UPDATE ai_parse_job
                SET status = :status,
                    error_message = :error_message,
                    retry_count = retry_count + 1,
                    updated_at = now()
                WHERE id = CAST(:parse_job_id AS uuid)
                """
            ),
            {
                "parse_job_id": parse_job_id,
                "status": status,
                "error_message": error_message,
            },
        )

    async def mark_sys_job_failed(
        self,
        *,
        job_id: str,
        worker_id: str,
        status: str,
        error_message: str,
    ) -> None:
        await self.session.execute(
            text(
                """
                UPDATE sys_job
                SET status = :status,
                    retry_count = retry_count + 1,
                    error_message = :error_message,
                    run_after = CASE
                        WHEN :status = 'queued'
                        THEN now() + (:retry_after_seconds * interval '1 second')
                        ELSE run_after
                    END,
                    failed_at = CASE WHEN :status = 'dead_letter' THEN now() ELSE failed_at END,
                    dead_letter_at = CASE
                        WHEN :status = 'dead_letter' THEN now()
                        ELSE dead_letter_at
                    END,
                    locked_by = NULL,
                    locked_at = NULL,
                    updated_at = now()
                WHERE id = CAST(:job_id AS uuid)
                  AND locked_by = :worker_id
                """
            ),
            {
                "job_id": job_id,
                "worker_id": worker_id,
                "status": status,
                "error_message": error_message,
                "retry_after_seconds": RETRY_AFTER_SECONDS,
            },
        )

    async def insert_dead_letter(self, *, job_id: str, reason: str) -> None:
        await self.session.execute(
            text(
                """
                INSERT INTO sys_job_dead_letter (
                    job_id,
                    tenant_id,
                    job_type,
                    queue,
                    reason,
                    payload
                )
                SELECT id, tenant_id, job_type, queue, :reason, payload
                FROM sys_job
                WHERE id = CAST(:job_id AS uuid)
                ON CONFLICT (job_id) DO NOTHING
                """
            ),
            {"job_id": job_id, "reason": reason},
        )


def _sys_job_from_row(row: Mapping[str, Any]) -> SysParserJobRecord:
    values = dict(row)
    values["payload"] = json_object(values.get("payload"))
    job: SysParserJobRecord = SysParserJobRecord.model_validate(values)
    return job
