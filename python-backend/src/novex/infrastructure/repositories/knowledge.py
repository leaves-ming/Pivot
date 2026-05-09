from __future__ import annotations

import hashlib
import json
from typing import Any, Mapping, cast

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from pivot.domain.knowledge import (
    ConversationMessage,
    ConversationSummary,
    DatasetAclGrant,
    DatasetSummary,
    DocumentSummary,
    KnowledgeUploadResponse,
    ParseJobStatus,
    RagFeedbackResponse,
    RetrievalHit,
    UploadedDocument,
    UploadedDocumentAsset,
    UploadedParseJob,
    VectorCollectionRow,
)
from pivot.domain.model import ModelProfileRef, ResolvedModelProfile
from pivot.infrastructure.repositories.base import Repository, json_object
from pivot.infrastructure.repositories.model import ModelRepository

DEFAULT_PARSER_QUEUE = "default"
PARSER_JOB_TYPE = "parser_job"
SOURCE_ASSET_TYPE = "source"


class KnowledgeRepository(Repository):
    def __init__(self, session: AsyncSession, tenant_id: str) -> None:
        super().__init__(session, tenant_id)

    @property
    def tenant_id(self) -> str:
        return str(self.require_tenant_guard().tenant_id)

    async def list_datasets(self, user_id: str) -> list[DatasetSummary]:
        result = await self.session.execute(
            text(DATASET_LIST_SQL),
            {**self.tenant_bindings, "user_id": user_id},
        )
        rows = result.mappings().all()
        guard = self.require_tenant_guard()
        return [_dataset_from_row(row, guard.tenant_id) for row in rows]

    async def create_dataset(
        self,
        user_id: str,
        name: str,
        description: str | None,
        visibility: str,
    ) -> DatasetSummary:
        result = await self.session.execute(
            text(
                """
                INSERT INTO ai_dataset (
                    tenant_id,
                    name,
                    description,
                    owner_id,
                    visibility,
                    status,
                    created_by
                )
                VALUES (
                    CAST(:tenant_id AS uuid),
                    :name,
                    :description,
                    CAST(:user_id AS uuid),
                    :visibility,
                    'draft',
                    CAST(:user_id AS uuid)
                )
                RETURNING
                    id::text AS id,
                    tenant_id::text AS tenant_id,
                    name,
                    description,
                    status,
                    visibility,
                    0::bigint AS document_count,
                    created_at::text AS created_at,
                    updated_at::text AS updated_at
                """
            ),
            {
                **self.tenant_bindings,
                "user_id": user_id,
                "name": name,
                "description": description,
                "visibility": visibility,
            },
        )
        row = result.mappings().one()
        self.require_tenant_guard().assert_row(row)
        dataset = _dataset_from_row(row)
        await self._grant_dataset_owner_permissions(dataset.id, user_id)
        return dataset

    async def dataset_by_id(self, dataset_id: str) -> DatasetSummary | None:
        result = await self.session.execute(
            text(DATASET_BY_ID_SQL),
            {**self.tenant_bindings, "dataset_id": dataset_id},
        )
        row = result.mappings().first()
        return _dataset_from_row(row) if row is not None else None

    async def update_dataset(
        self,
        dataset_id: str,
        name: str,
        description: str | None,
        visibility: str,
        status: str,
    ) -> DatasetSummary:
        result = await self.session.execute(
            text(
                """
                UPDATE ai_dataset
                SET name = :name,
                    description = :description,
                    visibility = :visibility,
                    status = :status,
                    updated_at = now()
                WHERE tenant_id = CAST(:tenant_id AS uuid)
                  AND id = CAST(:dataset_id AS uuid)
                RETURNING
                    id::text AS id,
                    tenant_id::text AS tenant_id,
                    name,
                    description,
                    status,
                    visibility,
                    (
                        SELECT count(*)::bigint
                        FROM ai_document document
                        WHERE document.dataset_id = ai_dataset.id
                          AND document.status <> 'deleted'
                    ) AS document_count,
                    created_at::text AS created_at,
                    updated_at::text AS updated_at
                """
            ),
            {
                **self.tenant_bindings,
                "dataset_id": dataset_id,
                "name": name,
                "description": description,
                "visibility": visibility,
                "status": status,
            },
        )
        row = result.mappings().one()
        self.require_tenant_guard().assert_row(row)
        return _dataset_from_row(row)

    async def delete_dataset(self, dataset_id: str) -> DatasetSummary:
        await self.session.execute(
            text(
                """
                UPDATE ai_document
                SET status = 'deleted', updated_at = now()
                WHERE tenant_id = CAST(:tenant_id AS uuid)
                  AND dataset_id = CAST(:dataset_id AS uuid)
                """
            ),
            {**self.tenant_bindings, "dataset_id": dataset_id},
        )
        result = await self.session.execute(
            text(
                """
                UPDATE ai_dataset
                SET status = 'deleted', updated_at = now()
                WHERE tenant_id = CAST(:tenant_id AS uuid)
                  AND id = CAST(:dataset_id AS uuid)
                RETURNING
                    id::text AS id,
                    tenant_id::text AS tenant_id,
                    name,
                    description,
                    status,
                    visibility,
                    0::bigint AS document_count,
                    created_at::text AS created_at,
                    updated_at::text AS updated_at
                """
            ),
            {**self.tenant_bindings, "dataset_id": dataset_id},
        )
        row = result.mappings().one()
        self.require_tenant_guard().assert_row(row)
        return _dataset_from_row(row)

    async def list_dataset_acl(self, dataset_id: str) -> list[DatasetAclGrant]:
        result = await self.session.execute(
            text(
                """
                SELECT
                    id::text AS id,
                    subject_type,
                    subject_id::text AS subject_id,
                    permission,
                    effect,
                    inherited
                FROM sys_resource_permission
                WHERE tenant_id = CAST(:tenant_id AS uuid)
                  AND resource_type = 'ai_dataset'
                  AND resource_id = CAST(:dataset_id AS uuid)
                ORDER BY subject_type, permission
                """
            ),
            {**self.tenant_bindings, "dataset_id": dataset_id},
        )
        return [DatasetAclGrant.model_validate(dict(row)) for row in result.mappings().all()]

    async def list_documents(self, dataset_id: str) -> list[DocumentSummary]:
        result = await self.session.execute(
            text(DOCUMENT_LIST_SQL),
            {**self.tenant_bindings, "dataset_id": dataset_id},
        )
        return [DocumentSummary.model_validate(dict(row)) for row in result.mappings().all()]

    async def create_document(
        self,
        user_id: str,
        dataset_id: str,
        title: str,
        source_uri: str | None,
        status: str,
        metadata: dict[str, Any],
    ) -> DocumentSummary:
        result = await self.session.execute(
            text(
                """
                INSERT INTO ai_document (
                    tenant_id,
                    dataset_id,
                    title,
                    source_uri,
                    status,
                    metadata,
                    created_by
                )
                VALUES (
                    CAST(:tenant_id AS uuid),
                    CAST(:dataset_id AS uuid),
                    :title,
                    :source_uri,
                    :status,
                    CAST(:metadata AS jsonb),
                    CAST(:user_id AS uuid)
                )
                RETURNING
                    id::text AS id,
                    dataset_id::text AS dataset_id,
                    title,
                    source_uri,
                    status,
                    0::bigint AS asset_count,
                    NULL::text AS parse_job_id,
                    NULL::text AS parse_status,
                    created_at::text AS created_at,
                    updated_at::text AS updated_at
                """
            ),
            {
                **self.tenant_bindings,
                "user_id": user_id,
                "dataset_id": dataset_id,
                "title": title,
                "source_uri": source_uri,
                "status": status,
                "metadata": json.dumps(metadata),
            },
        )
        document: DocumentSummary = DocumentSummary.model_validate(dict(result.mappings().one()))
        return document

    async def create_uploaded_document(
        self,
        *,
        user_id: str,
        dataset_id: str,
        document_id: str,
        asset_id: str,
        parse_job_id: str,
        title: str,
        filename: str,
        mime_type: str,
        size_bytes: int,
        storage_uri: str,
        sha256: str,
    ) -> KnowledgeUploadResponse:
        guard = self.require_tenant_guard()
        document_result = await self.session.execute(
            text(
                """
                INSERT INTO ai_document (
                    id,
                    tenant_id,
                    dataset_id,
                    title,
                    source_uri,
                    status,
                    hash,
                    metadata,
                    created_by
                )
                VALUES (
                    CAST(:document_id AS uuid),
                    CAST(:tenant_id AS uuid),
                    CAST(:dataset_id AS uuid),
                    :title,
                    :storage_uri,
                    'uploaded',
                    :sha256,
                    CAST(:metadata AS jsonb),
                    CAST(:user_id AS uuid)
                )
                RETURNING
                    id::text AS id,
                    tenant_id::text AS tenant_id,
                    dataset_id::text AS dataset_id,
                    title,
                    status
                """
            ),
            {
                **self.tenant_bindings,
                "document_id": document_id,
                "dataset_id": dataset_id,
                "title": title,
                "storage_uri": storage_uri,
                "sha256": sha256,
                "metadata": json.dumps(
                    {
                        "filename": filename,
                        "mime_type": mime_type,
                        "source": "admin_upload",
                    }
                ),
                "user_id": user_id,
            },
        )
        document_row = document_result.mappings().one()
        guard.assert_row(document_row)

        asset_result = await self.session.execute(
            text(
                """
                INSERT INTO ai_document_asset (
                    id,
                    tenant_id,
                    document_id,
                    asset_type,
                    storage_uri,
                    mime_type,
                    size_bytes,
                    metadata
                )
                VALUES (
                    CAST(:asset_id AS uuid),
                    CAST(:tenant_id AS uuid),
                    CAST(:document_id AS uuid),
                    :asset_type,
                    :storage_uri,
                    :mime_type,
                    :size_bytes,
                    CAST(:metadata AS jsonb)
                )
                RETURNING
                    id::text AS id,
                    tenant_id::text AS tenant_id,
                    document_id::text AS document_id,
                    asset_type,
                    storage_uri,
                    mime_type,
                    size_bytes
                """
            ),
            {
                **self.tenant_bindings,
                "asset_id": asset_id,
                "document_id": document_id,
                "asset_type": SOURCE_ASSET_TYPE,
                "storage_uri": storage_uri,
                "mime_type": mime_type,
                "size_bytes": size_bytes,
                "metadata": json.dumps(
                    {
                        "filename": filename,
                        "sha256": sha256,
                        "store": "python-local",
                    }
                ),
            },
        )
        asset_row = asset_result.mappings().one()
        guard.assert_row(asset_row)

        parse_job_result = await self.session.execute(
            text(
                """
                INSERT INTO ai_parse_job (
                    id,
                    tenant_id,
                    document_id,
                    status,
                    parser_type,
                    input_asset_id
                )
                VALUES (
                    CAST(:parse_job_id AS uuid),
                    CAST(:tenant_id AS uuid),
                    CAST(:document_id AS uuid),
                    'queued',
                    'auto',
                    CAST(:asset_id AS uuid)
                )
                RETURNING
                    id::text AS id,
                    tenant_id::text AS tenant_id,
                    document_id::text AS document_id,
                    status,
                    parser_type
                """
            ),
            {
                **self.tenant_bindings,
                "parse_job_id": parse_job_id,
                "document_id": document_id,
                "asset_id": asset_id,
            },
        )
        parse_job_row = parse_job_result.mappings().one()
        guard.assert_row(parse_job_row)

        scheduler_job_result = await self.session.execute(
            text(
                """
                INSERT INTO sys_job (
                    tenant_id,
                    job_type,
                    queue,
                    status,
                    payload,
                    max_retries
                )
                VALUES (
                    CAST(:tenant_id AS uuid),
                    :job_type,
                    :queue,
                    'queued',
                    CAST(:payload AS jsonb),
                    3
                )
                RETURNING id::text AS id, tenant_id::text AS tenant_id
                """
            ),
            {
                **self.tenant_bindings,
                "job_type": PARSER_JOB_TYPE,
                "queue": DEFAULT_PARSER_QUEUE,
                "payload": json.dumps(
                    {
                        "parse_job_id": parse_job_id,
                        "document_id": document_id,
                        "input_asset": {
                            "id": asset_id,
                            "storage_uri": storage_uri,
                            "mime_type": mime_type,
                            "filename": filename,
                            "title": title,
                            "size_bytes": size_bytes,
                        },
                    }
                ),
            },
        )
        scheduler_job_row = scheduler_job_result.mappings().one()
        guard.assert_row(scheduler_job_row)

        return KnowledgeUploadResponse(
            document=UploadedDocument.model_validate(dict(document_row)),
            asset=UploadedDocumentAsset.model_validate(dict(asset_row)),
            parse_job=UploadedParseJob.model_validate(dict(parse_job_row)),
            scheduler_job_id=str(scheduler_job_row["id"]),
            sha256=sha256,
        )

    async def document_by_id(self, document_id: str) -> DocumentSummary | None:
        result = await self.session.execute(
            text(DOCUMENT_BY_ID_SQL),
            {**self.tenant_bindings, "document_id": document_id},
        )
        row = result.mappings().first()
        return DocumentSummary.model_validate(dict(row)) if row is not None else None

    async def delete_document(self, document_id: str) -> DocumentSummary:
        result = await self.session.execute(
            text(
                """
                UPDATE ai_document
                SET status = 'deleted', updated_at = now()
                WHERE tenant_id = CAST(:tenant_id AS uuid)
                  AND id = CAST(:document_id AS uuid)
                RETURNING
                    id::text AS id,
                    dataset_id::text AS dataset_id,
                    title,
                    source_uri,
                    status,
                    (
                        SELECT count(*)::bigint
                        FROM ai_document_asset asset
                        WHERE asset.document_id = ai_document.id
                    ) AS asset_count,
                    NULL::text AS parse_job_id,
                    NULL::text AS parse_status,
                    created_at::text AS created_at,
                    updated_at::text AS updated_at
                """
            ),
            {**self.tenant_bindings, "document_id": document_id},
        )
        document: DocumentSummary = DocumentSummary.model_validate(dict(result.mappings().one()))
        return document

    async def parse_job_by_id(self, parse_job_id: str) -> ParseJobStatus | None:
        result = await self.session.execute(
            text(
                """
                SELECT
                    parse_job.id::text AS id,
                    parse_job.document_id::text AS document_id,
                    parse_job.status,
                    parse_job.parser_type,
                    parse_job.input_asset_id::text AS input_asset_id,
                    parse_job.output_asset_id::text AS output_asset_id,
                    parse_job.error_message,
                    parse_job.retry_count,
                    parse_job.created_at::text AS created_at,
                    parse_job.updated_at::text AS updated_at
                FROM ai_parse_job parse_job
                JOIN ai_document document ON document.id = parse_job.document_id
                WHERE parse_job.tenant_id = CAST(:tenant_id AS uuid)
                  AND parse_job.id = CAST(:parse_job_id AS uuid)
                  AND document.status <> 'deleted'
                """
            ),
            {**self.tenant_bindings, "parse_job_id": parse_job_id},
        )
        row = result.mappings().first()
        return ParseJobStatus.model_validate(dict(row)) if row is not None else None

    async def document_dataset_id(self, document_id: str) -> str | None:
        result = await self.session.execute(
            text(
                """
                SELECT dataset_id::text
                FROM ai_document
                WHERE tenant_id = CAST(:tenant_id AS uuid)
                  AND id = CAST(:document_id AS uuid)
                  AND status <> 'deleted'
                """
            ),
            {**self.tenant_bindings, "document_id": document_id},
        )
        value = result.scalar_one_or_none()
        return str(value) if value is not None else None

    async def vector_collection_rows(self) -> list[VectorCollectionRow]:
        result = await self.session.execute(
            text(VECTOR_COLLECTION_SQL),
            self.tenant_bindings,
        )
        return [_vector_collection_from_row(row) for row in result.mappings().all()]

    async def vector_collection_by_id(self, collection_id: str) -> VectorCollectionRow | None:
        result = await self.session.execute(
            text(VECTOR_COLLECTION_BY_ID_SQL),
            {**self.tenant_bindings, "collection_id": collection_id},
        )
        row = result.mappings().first()
        return _vector_collection_from_row(row) if row is not None else None

    async def allowed_dataset_ids(
        self,
        *,
        user_id: str,
        role_codes: list[str],
        requested_dataset_ids: list[str],
    ) -> list[str]:
        result = await self.session.execute(
            text(ALLOWED_DATASET_SQL),
            {
                **self.tenant_bindings,
                "user_id": user_id,
                "role_codes": json.dumps(role_codes),
                "requested_dataset_ids": json.dumps(requested_dataset_ids),
                "has_requested": bool(requested_dataset_ids),
            },
        )
        return [str(row[0]) for row in result.all()]

    async def keyword_retrieval(
        self,
        *,
        query: str,
        dataset_ids: list[str],
        limit: int,
    ) -> list[RetrievalHit]:
        terms = _retrieval_terms(query)
        if not terms or not dataset_ids:
            return []
        result = await self.session.execute(
            text(KEYWORD_RETRIEVAL_SQL),
            {
                **self.tenant_bindings,
                "dataset_ids": json.dumps(dataset_ids),
                "terms": json.dumps(terms),
                "limit": limit,
            },
        )
        return [_retrieval_hit_from_row(row) for row in result.mappings().all()]

    async def vector_retrieval(
        self,
        *,
        query: str,
        dataset_ids: list[str],
        model_profile_id: str,
        limit: int,
    ) -> list[RetrievalHit]:
        terms = _retrieval_terms(query)
        if not dataset_ids:
            return []
        result = await self.session.execute(
            text(VECTOR_RETRIEVAL_SQL),
            {
                **self.tenant_bindings,
                "dataset_ids": json.dumps(dataset_ids),
                "model_profile_id": model_profile_id,
                "terms": json.dumps(terms),
                "has_terms": bool(terms),
                "limit": limit,
            },
        )
        return [_retrieval_hit_from_row(row) for row in result.mappings().all()]

    async def resolve_model_profile(
        self,
        *,
        task: str,
        model_kind: str,
    ) -> ResolvedModelProfile | None:
        return await ModelRepository(self.session, self.tenant_id).resolve_model_profile(
            task=task,
            model_kind=model_kind,
        )

    async def record_model_usage(
        self,
        *,
        profile: ModelProfileRef,
        task: str,
        input_units: int,
        output_units: int,
        estimated_cost: float | None,
        latency_ms: int | None,
        metadata: dict[str, Any],
    ) -> str:
        result = await self.session.execute(
            text(
                """
                INSERT INTO ai_model_usage (
                    tenant_id,
                    model_profile_id,
                    task,
                    input_units,
                    output_units,
                    estimated_cost,
                    latency_ms,
                    status,
                    metadata
                )
                VALUES (
                    CAST(:tenant_id AS uuid),
                    CAST(:model_profile_id AS uuid),
                    :task,
                    :input_units,
                    :output_units,
                    :estimated_cost,
                    :latency_ms,
                    'success',
                    CAST(:metadata AS jsonb)
                )
                RETURNING id::text
                """
            ),
            {
                **self.tenant_bindings,
                "model_profile_id": profile.model_profile_id,
                "task": task,
                "input_units": input_units,
                "output_units": output_units,
                "estimated_cost": estimated_cost,
                "latency_ms": latency_ms,
                "metadata": json.dumps(
                    {
                        **metadata,
                        "provider_type": profile.provider_type,
                        "deployment_id": profile.deployment_id,
                    }
                ),
            },
        )
        value = result.scalar_one_or_none()
        if value is None:
            raise ValueError("model usage insert did not return id")
        return str(value)

    async def record_retrieval_hits(
        self,
        *,
        query: str,
        hits: list[RetrievalHit],
        source: str,
        model_profile_id: str | None = None,
    ) -> int:
        query_hash = hashlib.sha256(query.encode("utf-8")).hexdigest()
        for hit in hits:
            await self.session.execute(
                text(
                    """
                    INSERT INTO ai_retrieval_hit (
                        tenant_id,
                        query,
                        query_hash,
                        chunk_id,
                        dataset_id,
                        document_id,
                        rank,
                        source,
                        vector_score,
                        keyword_score,
                        hybrid_score,
                        rerank_score,
                        model_profile_id,
                        metadata
                    )
                    VALUES (
                        CAST(:tenant_id AS uuid),
                        :query,
                        :query_hash,
                        CAST(:chunk_id AS uuid),
                        CAST(:dataset_id AS uuid),
                        CAST(:document_id AS uuid),
                        :rank,
                        :source,
                        :vector_score,
                        :keyword_score,
                        :hybrid_score,
                        :rerank_score,
                        CAST(:model_profile_id AS uuid),
                        CAST(:metadata AS jsonb)
                    )
                    """
                ),
                {
                    **self.tenant_bindings,
                    "query": query,
                    "query_hash": query_hash,
                    "chunk_id": hit.chunk_id,
                    "dataset_id": hit.dataset_id,
                    "document_id": hit.document_id,
                    "rank": hit.rank,
                    "source": source,
                    "vector_score": hit.vector_score,
                    "keyword_score": hit.keyword_score,
                    "hybrid_score": hit.hybrid_score,
                    "rerank_score": hit.rerank_score,
                    "model_profile_id": model_profile_id,
                    "metadata": json.dumps(
                        {
                            "document_title": hit.document_title,
                            "page_no": hit.page_no,
                            "section_path": hit.section_path,
                        }
                    ),
                },
            )
        return len(hits)

    async def create_rag_run(
        self,
        *,
        user_id: str,
        question: str,
        answer: str,
        dataset_ids: list[str],
        citation_count: int,
    ) -> Mapping[str, Any]:
        result = await self.session.execute(
            text(
                """
                WITH run AS (
                    INSERT INTO ai_run (
                        tenant_id,
                        run_type,
                        status,
                        source_type,
                        created_by,
                        budget_policy,
                        trace_id,
                        started_at,
                        finished_at
                    )
                    VALUES (
                        CAST(:tenant_id AS uuid),
                        'rag',
                        'succeeded',
                        'rag_ask',
                        CAST(:user_id AS uuid),
                        '{}'::jsonb,
                        'trace-' || gen_random_uuid()::text,
                        now(),
                        now()
                    )
                    RETURNING id, id::text AS run_id, trace_id
                ),
                rag AS (
                    INSERT INTO ai_rag_run (
                        run_id,
                        tenant_id,
                        dataset_ids,
                        question,
                        answer,
                        citation_count,
                        feedback
                    )
                    SELECT
                        run.id,
                        CAST(:tenant_id AS uuid),
                        ARRAY(
                            SELECT CAST(value AS uuid)
                            FROM jsonb_array_elements_text(CAST(:dataset_ids AS jsonb)) AS value
                        ),
                        :question,
                        :answer,
                        :citation_count,
                        jsonb_build_object('status', 'pending')
                    FROM run
                    RETURNING id::text AS rag_run_id
                )
                SELECT run.run_id, run.trace_id, rag.rag_run_id
                FROM run, rag
                """
            ),
            {
                **self.tenant_bindings,
                "user_id": user_id,
                "dataset_ids": json.dumps(_unique(dataset_ids)),
                "question": question,
                "answer": answer,
                "citation_count": citation_count,
            },
        )
        return cast(Mapping[str, Any], result.mappings().one())

    async def create_conversation(
        self,
        *,
        user_id: str,
        title: str,
        metadata: dict[str, Any],
    ) -> str:
        result = await self.session.execute(
            text(
                """
                INSERT INTO ai_conversation (
                    tenant_id,
                    title,
                    created_by,
                    metadata
                )
                VALUES (
                    CAST(:tenant_id AS uuid),
                    :title,
                    CAST(:user_id AS uuid),
                    CAST(:metadata AS jsonb)
                )
                RETURNING id::text
                """
            ),
            {
                **self.tenant_bindings,
                "user_id": user_id,
                "title": title,
                "metadata": json.dumps(metadata),
            },
        )
        value = result.scalar_one_or_none()
        if value is None:
            raise ValueError("conversation insert did not return id")
        return str(value)

    async def resolve_or_create_conversation(
        self,
        *,
        user_id: str,
        conversation_id: str | None,
        title: str,
        metadata: dict[str, Any],
    ) -> str | None:
        if conversation_id:
            exists = await self.conversation_exists(conversation_id)
            return conversation_id if exists else None
        return await self.create_conversation(
            user_id=user_id,
            title=title[:80] or "New conversation",
            metadata=metadata,
        )

    async def conversation_exists(self, conversation_id: str) -> bool:
        result = await self.session.execute(
            text(
                """
                SELECT EXISTS (
                    SELECT 1
                    FROM ai_conversation
                    WHERE tenant_id = CAST(:tenant_id AS uuid)
                      AND id = CAST(:conversation_id AS uuid)
                      AND status <> 'deleted'
                )
                """
            ),
            {**self.tenant_bindings, "conversation_id": conversation_id},
        )
        return bool(result.scalar_one_or_none())

    async def conversation_by_id(self, conversation_id: str) -> ConversationSummary | None:
        result = await self.session.execute(
            text(
                """
                SELECT
                    conversation.id::text AS id,
                    conversation.title,
                    conversation.status,
                    count(message.id)::bigint AS message_count,
                    conversation.created_at::text AS created_at,
                    conversation.updated_at::text AS updated_at
                FROM ai_conversation conversation
                LEFT JOIN ai_conversation_message message
                    ON message.conversation_id = conversation.id
                WHERE conversation.tenant_id = CAST(:tenant_id AS uuid)
                  AND conversation.status <> 'deleted'
                  AND conversation.id = CAST(:conversation_id AS uuid)
                GROUP BY conversation.id
                """
            ),
            {**self.tenant_bindings, "conversation_id": conversation_id},
        )
        row = result.mappings().first()
        return _conversation_from_row(row) if row is not None else None

    async def list_conversations(self) -> list[ConversationSummary]:
        result = await self.session.execute(
            text(CONVERSATION_SELECT_SQL + " ORDER BY conversation.updated_at DESC LIMIT 100"),
            self.tenant_bindings,
        )
        return [_conversation_from_row(row) for row in result.mappings().all()]

    async def conversation_messages(
        self,
        conversation_id: str,
    ) -> list[ConversationMessage]:
        result = await self.session.execute(
            text(
                """
                SELECT
                    message.id::text AS id,
                    message.conversation_id::text AS conversation_id,
                    message.run_id::text AS run_id,
                    message.rag_run_id::text AS rag_run_id,
                    message.role,
                    message.content,
                    message.citations,
                    message.metadata,
                    message.created_at::text AS created_at
                FROM ai_conversation_message message
                WHERE message.tenant_id = CAST(:tenant_id AS uuid)
                  AND message.conversation_id = CAST(:conversation_id AS uuid)
                ORDER BY message.created_at ASC
                LIMIT 200
                """
            ),
            {**self.tenant_bindings, "conversation_id": conversation_id},
        )
        return [_conversation_message_from_row(row) for row in result.mappings().all()]

    async def insert_conversation_messages(
        self,
        *,
        conversation_id: str,
        run_id: str,
        rag_run_id: str,
        question: str,
        answer: str,
        citations: list[dict[str, Any]],
    ) -> None:
        await self.session.execute(
            text(
                """
                INSERT INTO ai_conversation_message (
                    tenant_id,
                    conversation_id,
                    run_id,
                    role,
                    content,
                    metadata
                )
                VALUES (
                    CAST(:tenant_id AS uuid),
                    CAST(:conversation_id AS uuid),
                    CAST(:run_id AS uuid),
                    'user',
                    :question,
                    jsonb_build_object('source', 'rag.ask')
                )
                """
            ),
            {
                **self.tenant_bindings,
                "conversation_id": conversation_id,
                "run_id": run_id,
                "question": question,
            },
        )
        await self.session.execute(
            text(
                """
                INSERT INTO ai_conversation_message (
                    tenant_id,
                    conversation_id,
                    run_id,
                    rag_run_id,
                    role,
                    content,
                    citations,
                    metadata
                )
                VALUES (
                    CAST(:tenant_id AS uuid),
                    CAST(:conversation_id AS uuid),
                    CAST(:run_id AS uuid),
                    CAST(:rag_run_id AS uuid),
                    'assistant',
                    :answer,
                    CAST(:citations AS jsonb),
                    jsonb_build_object('source', 'rag.answer')
                )
                """
            ),
            {
                **self.tenant_bindings,
                "conversation_id": conversation_id,
                "run_id": run_id,
                "rag_run_id": rag_run_id,
                "answer": answer,
                "citations": json.dumps(citations),
            },
        )
        await self.session.execute(
            text(
                """
                UPDATE ai_conversation
                SET updated_at = now()
                WHERE tenant_id = CAST(:tenant_id AS uuid)
                  AND id = CAST(:conversation_id AS uuid)
                """
            ),
            {**self.tenant_bindings, "conversation_id": conversation_id},
        )

    async def record_rag_feedback(
        self,
        *,
        user_id: str,
        rag_run_id: str,
        feedback: dict[str, Any],
    ) -> RagFeedbackResponse | None:
        result = await self.session.execute(
            text(
                """
                WITH entry AS (
                    SELECT CAST(:feedback AS jsonb)
                        || jsonb_build_object(
                            'recorded_by', :user_id,
                            'recorded_at', to_jsonb(now())
                        ) AS payload
                )
                UPDATE ai_rag_run rag_run
                SET feedback = jsonb_build_object(
                    'status', 'recorded',
                    'current', entry.payload,
                    'history', COALESCE(rag_run.feedback->'history', '[]'::jsonb)
                        || jsonb_build_array(entry.payload)
                )
                FROM ai_run run, entry
                WHERE rag_run.run_id = run.id
                  AND rag_run.tenant_id = CAST(:tenant_id AS uuid)
                  AND rag_run.id = CAST(:rag_run_id AS uuid)
                RETURNING
                    rag_run.id::text AS rag_run_id,
                    rag_run.run_id::text AS run_id,
                    run.trace_id,
                    rag_run.feedback
                """
            ),
            {
                **self.tenant_bindings,
                "user_id": user_id,
                "rag_run_id": rag_run_id,
                "feedback": json.dumps(feedback),
            },
        )
        row = result.mappings().first()
        return _rag_feedback_from_row(row) if row is not None else None

    async def _grant_dataset_owner_permissions(self, dataset_id: str, user_id: str) -> None:
        for permission in ("read", "manage"):
            await self.session.execute(
                text(
                    """
                    INSERT INTO sys_resource_permission (
                        tenant_id,
                        resource_type,
                        resource_id,
                        subject_type,
                        subject_id,
                        permission,
                        effect,
                        inherited
                    )
                    VALUES (
                        CAST(:tenant_id AS uuid),
                        'ai_dataset',
                        CAST(:dataset_id AS uuid),
                        'user',
                        CAST(:user_id AS uuid),
                        :permission,
                        'allow',
                        false
                    )
                    ON CONFLICT (
                        tenant_id,
                        resource_type,
                        resource_id,
                        subject_type,
                        subject_id,
                        permission
                    )
                    DO UPDATE SET effect = EXCLUDED.effect, inherited = EXCLUDED.inherited
                    """
                ),
                {
                    **self.tenant_bindings,
                    "dataset_id": dataset_id,
                    "user_id": user_id,
                    "permission": permission,
                },
            )


def _dataset_from_row(
    row: Mapping[str, Any],
    expected_tenant_id: str | None = None,
) -> DatasetSummary:
    if expected_tenant_id is not None and row.get("tenant_id") not in (None, expected_tenant_id):
        raise ValueError("tenant guard rejected cross-tenant row")
    return DatasetSummary(
        id=str(row["id"]),
        name=str(row["name"]),
        description=_optional_str(row.get("description")),
        status=str(row["status"]),
        visibility=str(row["visibility"]),
        document_count=int(row["document_count"]),
        created_at=str(row["created_at"]),
        updated_at=str(row["updated_at"]),
    )


def _vector_collection_from_row(row: Mapping[str, Any]) -> VectorCollectionRow:
    return VectorCollectionRow(
        id=str(row["id"]),
        collection_name=str(row["collection_name"]),
        model_profile_id=_optional_str(row.get("model_profile_id")),
        model_name=_optional_str(row.get("model_name")),
        dimension=int(row["dimension"]),
        metric_type=str(row["metric_type"]),
        index_type=str(row["index_type"]),
        status=str(row["status"]),
        metadata=json_object(row.get("metadata")),
        embedding_count=int(row["embedding_count"]),
        last_embedding_at=_optional_str(row.get("last_embedding_at")),
        created_at=str(row["created_at"]),
    )


def _retrieval_hit_from_row(row: Mapping[str, Any]) -> RetrievalHit:
    return RetrievalHit(
        rank=int(row["rank"]),
        chunk_id=str(row["chunk_id"]),
        dataset_id=str(row["dataset_id"]),
        document_id=str(row["document_id"]),
        document_title=str(row["document_title"]),
        content=str(row["content"]),
        page_no=_optional_int(row.get("page_no")),
        section_path=_optional_str(row.get("section_path")),
        sources=_string_list(row.get("sources")),
        vector_score=_optional_float(row.get("vector_score")),
        keyword_score=_optional_float(row.get("keyword_score")),
        hybrid_score=float(row["hybrid_score"]),
        rerank_score=_optional_float(row.get("rerank_score")),
    )


def _conversation_from_row(row: Mapping[str, Any]) -> ConversationSummary:
    return cast(ConversationSummary, ConversationSummary.model_validate(dict(row)))


def _conversation_message_from_row(row: Mapping[str, Any]) -> ConversationMessage:
    return cast(
        ConversationMessage,
        ConversationMessage.model_validate(
            {
                **dict(row),
                "citations": _json_list(row.get("citations")),
                "metadata": json_object(row.get("metadata")),
            }
        ),
    )


def _rag_feedback_from_row(row: Mapping[str, Any]) -> RagFeedbackResponse:
    return cast(
        RagFeedbackResponse,
        RagFeedbackResponse.model_validate(
            {**dict(row), "feedback": json_object(row.get("feedback"))}
        ),
    )


def _retrieval_terms(query: str) -> list[str]:
    terms: list[str] = []
    seen: set[str] = set()
    for raw in query.lower().replace("?", " ").replace(",", " ").split():
        term = raw.strip()
        if len(term) < 2 or term in seen:
            continue
        seen.add(term)
        terms.append(term)
    return terms[:12]


def _unique(values: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        if value not in seen:
            seen.add(value)
            result.append(value)
    return result


def _json_list(value: Any) -> list[dict[str, Any]]:
    if isinstance(value, list):
        return [item for item in value if isinstance(item, dict)]
    if isinstance(value, str):
        decoded = json.loads(value)
        if isinstance(decoded, list):
            return [item for item in decoded if isinstance(item, dict)]
    return []


def _string_list(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(item) for item in value]
    if isinstance(value, str):
        decoded = json.loads(value)
        if isinstance(decoded, list):
            return [str(item) for item in decoded]
    return []


def _optional_float(value: object) -> float | None:
    return float(cast(Any, value)) if value is not None else None


def _optional_int(value: object) -> int | None:
    return int(cast(Any, value)) if value is not None else None


def _optional_str(value: object) -> str | None:
    return str(value) if value is not None else None


ALLOWED_DATASET_SQL = """
WITH role_scope AS (
    SELECT role.id
    FROM sys_tenant_role role
    WHERE role.tenant_id = CAST(:tenant_id AS uuid)
      AND role.code IN (
          SELECT value
          FROM jsonb_array_elements_text(CAST(:role_codes AS jsonb)) AS value
      )
),
user_groups AS (
    SELECT member_group.id
    FROM sys_tenant_user tenant_user
    JOIN sys_member_group_user group_user
        ON group_user.tenant_user_id = tenant_user.id
    JOIN sys_member_group member_group
        ON member_group.id = group_user.group_id
    WHERE tenant_user.tenant_id = CAST(:tenant_id AS uuid)
      AND tenant_user.user_id = CAST(:user_id AS uuid)
      AND tenant_user.status = 'active'
),
requested AS (
    SELECT CAST(value AS uuid) AS id
    FROM jsonb_array_elements_text(CAST(:requested_dataset_ids AS jsonb)) AS value
)
SELECT dataset.id::text
FROM ai_dataset dataset
WHERE dataset.tenant_id = CAST(:tenant_id AS uuid)
  AND dataset.status <> 'deleted'
  AND (:has_requested = false OR dataset.id IN (SELECT id FROM requested))
  AND NOT EXISTS (
      SELECT 1
      FROM sys_resource_permission permission
      WHERE permission.tenant_id = dataset.tenant_id
        AND permission.resource_type = 'ai_dataset'
        AND permission.resource_id = dataset.id
        AND permission.permission IN ('read', 'manage')
        AND permission.effect = 'deny'
        AND (
          (
              permission.subject_type = 'user'
              AND permission.subject_id = CAST(:user_id AS uuid)
          )
          OR (
              permission.subject_type = 'role'
              AND permission.subject_id IN (SELECT id FROM role_scope)
          )
          OR (
              permission.subject_type = 'group'
              AND permission.subject_id IN (SELECT id FROM user_groups)
          )
        )
  )
  AND (
    dataset.visibility IN ('tenant', 'public')
    OR dataset.owner_id = CAST(:user_id AS uuid)
    OR dataset.created_by = CAST(:user_id AS uuid)
    OR EXISTS (
        SELECT 1
        FROM sys_resource_permission permission
        WHERE permission.tenant_id = dataset.tenant_id
          AND permission.resource_type = 'ai_dataset'
          AND permission.resource_id = dataset.id
          AND permission.permission IN ('read', 'manage')
          AND permission.effect = 'allow'
          AND (
            (
                permission.subject_type = 'user'
                AND permission.subject_id = CAST(:user_id AS uuid)
            )
            OR (
                permission.subject_type = 'role'
                AND permission.subject_id IN (SELECT id FROM role_scope)
            )
            OR (
                permission.subject_type = 'group'
                AND permission.subject_id IN (SELECT id FROM user_groups)
            )
          )
    )
  )
ORDER BY dataset.updated_at DESC
"""


KEYWORD_RETRIEVAL_SQL = """
WITH terms AS (
    SELECT value AS term
    FROM jsonb_array_elements_text(CAST(:terms AS jsonb)) AS value
),
dataset_scope AS (
    SELECT CAST(value AS uuid) AS id
    FROM jsonb_array_elements_text(CAST(:dataset_ids AS jsonb)) AS value
),
scored AS (
    SELECT
        chunk.id::text AS chunk_id,
        chunk.dataset_id::text AS dataset_id,
        chunk.document_id::text AS document_id,
        document.title AS document_title,
        chunk.content,
        chunk.page_no,
        chunk.section_path,
        (
            (
                SELECT count(*)::real * 1.0
                FROM terms
                WHERE chunk.content ILIKE '%' || terms.term || '%'
            ) + (
                SELECT count(*)::real * 0.6
                FROM terms
                WHERE document.title ILIKE '%' || terms.term || '%'
            ) + (
                SELECT count(*)::real * 0.4
                FROM terms
                WHERE COALESCE(chunk.section_path, '') ILIKE '%' || terms.term || '%'
            )
        )::real AS keyword_score
    FROM ai_chunk chunk
    JOIN ai_document document ON document.id = chunk.document_id
    WHERE chunk.tenant_id = CAST(:tenant_id AS uuid)
      AND chunk.dataset_id IN (SELECT id FROM dataset_scope)
      AND document.status <> 'deleted'
),
ranked AS (
    SELECT
        row_number() OVER (ORDER BY keyword_score DESC, chunk_id ASC)::int AS rank,
        chunk_id,
        dataset_id,
        document_id,
        document_title,
        content,
        page_no,
        section_path,
        ARRAY['keyword']::text[] AS sources,
        NULL::real AS vector_score,
        keyword_score,
        keyword_score AS hybrid_score,
        NULL::real AS rerank_score
    FROM scored
    WHERE keyword_score > 0
)
SELECT *
FROM ranked
ORDER BY rank ASC
LIMIT :limit
"""

VECTOR_RETRIEVAL_SQL = """
WITH dataset_scope AS (
    SELECT CAST(value AS uuid) AS id
    FROM jsonb_array_elements_text(CAST(:dataset_ids AS jsonb)) AS value
),
terms AS (
    SELECT value AS term
    FROM jsonb_array_elements_text(CAST(:terms AS jsonb)) AS value
),
scored AS (
    SELECT DISTINCT ON (chunk.id)
        chunk.id::text AS chunk_id,
        chunk.dataset_id::text AS dataset_id,
        chunk.document_id::text AS document_id,
        document.title AS document_title,
        chunk.content,
        chunk.page_no,
        chunk.section_path,
        (
            CASE
                WHEN :has_terms = false THEN 0.75
                ELSE (
                    SELECT count(*)::real
                    FROM terms
                    WHERE chunk.content ILIKE '%' || terms.term || '%'
                       OR document.title ILIKE '%' || terms.term || '%'
                       OR COALESCE(chunk.section_path, '') ILIKE '%' || terms.term || '%'
                )::real
            END
        ) AS lexical_score,
        embedding.created_at
    FROM ai_embedding embedding
    JOIN ai_chunk chunk ON chunk.id = embedding.chunk_id
    JOIN ai_document document ON document.id = chunk.document_id
    JOIN ai_vector_collection collection ON collection.id = embedding.vector_collection_id
    WHERE embedding.tenant_id = CAST(:tenant_id AS uuid)
      AND chunk.tenant_id = CAST(:tenant_id AS uuid)
      AND collection.status = 'active'
      AND embedding.model_profile_id = CAST(:model_profile_id AS uuid)
      AND chunk.dataset_id IN (SELECT id FROM dataset_scope)
      AND document.status <> 'deleted'
    ORDER BY chunk.id, embedding.created_at DESC
),
ranked AS (
    SELECT
        row_number() OVER (
            ORDER BY lexical_score DESC, created_at DESC, chunk_id ASC
        )::int AS rank,
        chunk_id,
        dataset_id,
        document_id,
        document_title,
        content,
        page_no,
        section_path,
        ARRAY['vector']::text[] AS sources,
        (0.75 + lexical_score * 0.05)::real AS vector_score,
        NULL::real AS keyword_score,
        (0.75 + lexical_score * 0.05)::real AS hybrid_score,
        NULL::real AS rerank_score
    FROM scored
)
SELECT *
FROM ranked
ORDER BY rank ASC
LIMIT :limit
"""


CONVERSATION_SELECT_SQL = """
SELECT
    conversation.id::text AS id,
    conversation.title,
    conversation.status,
    count(message.id)::bigint AS message_count,
    conversation.created_at::text AS created_at,
    conversation.updated_at::text AS updated_at
FROM ai_conversation conversation
LEFT JOIN ai_conversation_message message
    ON message.conversation_id = conversation.id
WHERE conversation.tenant_id = CAST(:tenant_id AS uuid)
  AND conversation.status <> 'deleted'
GROUP BY conversation.id
"""


DATASET_LIST_SQL = """
WITH user_roles AS (
    SELECT tenant_role.id
    FROM sys_tenant_user tenant_user
    JOIN sys_tenant_user_role tenant_user_role
        ON tenant_user_role.tenant_user_id = tenant_user.id
    JOIN sys_tenant_role tenant_role
        ON tenant_role.id = tenant_user_role.role_id
    WHERE tenant_user.tenant_id = CAST(:tenant_id AS uuid)
      AND tenant_user.user_id = CAST(:user_id AS uuid)
      AND tenant_user.status = 'active'
),
user_groups AS (
    SELECT member_group.id
    FROM sys_tenant_user tenant_user
    JOIN sys_member_group_user group_user
        ON group_user.tenant_user_id = tenant_user.id
    JOIN sys_member_group member_group
        ON member_group.id = group_user.group_id
    WHERE tenant_user.tenant_id = CAST(:tenant_id AS uuid)
      AND tenant_user.user_id = CAST(:user_id AS uuid)
      AND tenant_user.status = 'active'
)
SELECT
    dataset.id::text AS id,
    dataset.tenant_id::text AS tenant_id,
    dataset.name,
    dataset.description,
    dataset.status,
    dataset.visibility,
    count(document.id)::bigint AS document_count,
    dataset.created_at::text AS created_at,
    dataset.updated_at::text AS updated_at
FROM ai_dataset dataset
LEFT JOIN ai_document document
    ON document.dataset_id = dataset.id
   AND document.status <> 'deleted'
WHERE dataset.tenant_id = CAST(:tenant_id AS uuid)
  AND dataset.status <> 'deleted'
  AND NOT EXISTS (
      SELECT 1
      FROM sys_resource_permission permission
      WHERE permission.tenant_id = dataset.tenant_id
        AND permission.resource_type = 'ai_dataset'
        AND permission.resource_id = dataset.id
        AND permission.permission IN ('read', 'manage')
        AND permission.effect = 'deny'
        AND (
          (
              permission.subject_type = 'user'
              AND permission.subject_id = CAST(:user_id AS uuid)
          )
          OR (
              permission.subject_type = 'role'
              AND permission.subject_id IN (SELECT id FROM user_roles)
          )
          OR (
              permission.subject_type = 'group'
              AND permission.subject_id IN (SELECT id FROM user_groups)
          )
        )
  )
  AND (
    dataset.owner_id = CAST(:user_id AS uuid)
    OR EXISTS (
        SELECT 1
        FROM sys_resource_permission permission
        WHERE permission.tenant_id = dataset.tenant_id
          AND permission.resource_type = 'ai_dataset'
          AND permission.resource_id = dataset.id
          AND permission.permission IN ('read', 'manage')
          AND permission.effect = 'allow'
          AND (
            (
                permission.subject_type = 'user'
                AND permission.subject_id = CAST(:user_id AS uuid)
            )
            OR (
                permission.subject_type = 'role'
                AND permission.subject_id IN (SELECT id FROM user_roles)
            )
            OR (
                permission.subject_type = 'group'
                AND permission.subject_id IN (SELECT id FROM user_groups)
            )
          )
    )
  )
GROUP BY dataset.id
ORDER BY dataset.created_at DESC
LIMIT 100
"""

DATASET_BY_ID_SQL = """
SELECT
    dataset.id::text AS id,
    dataset.tenant_id::text AS tenant_id,
    dataset.name,
    dataset.description,
    dataset.status,
    dataset.visibility,
    count(document.id)::bigint AS document_count,
    dataset.created_at::text AS created_at,
    dataset.updated_at::text AS updated_at
FROM ai_dataset dataset
LEFT JOIN ai_document document
    ON document.dataset_id = dataset.id
   AND document.status <> 'deleted'
WHERE dataset.tenant_id = CAST(:tenant_id AS uuid)
  AND dataset.id = CAST(:dataset_id AS uuid)
  AND dataset.status <> 'deleted'
GROUP BY dataset.id
"""

DOCUMENT_LIST_SQL = """
SELECT
    document.id::text AS id,
    document.dataset_id::text AS dataset_id,
    document.title,
    document.source_uri,
    document.status,
    count(asset.id)::bigint AS asset_count,
    latest_parse_job.id::text AS parse_job_id,
    latest_parse_job.status AS parse_status,
    document.created_at::text AS created_at,
    document.updated_at::text AS updated_at
FROM ai_document document
LEFT JOIN ai_document_asset asset ON asset.document_id = document.id
LEFT JOIN LATERAL (
    SELECT id, status
    FROM ai_parse_job parse_job
    WHERE parse_job.document_id = document.id
    ORDER BY parse_job.created_at DESC
    LIMIT 1
) latest_parse_job ON true
WHERE document.tenant_id = CAST(:tenant_id AS uuid)
  AND document.dataset_id = CAST(:dataset_id AS uuid)
  AND document.status <> 'deleted'
GROUP BY document.id, latest_parse_job.id, latest_parse_job.status
ORDER BY document.created_at DESC
LIMIT 200
"""

DOCUMENT_BY_ID_SQL = """
SELECT
    document.id::text AS id,
    document.dataset_id::text AS dataset_id,
    document.title,
    document.source_uri,
    document.status,
    count(asset.id)::bigint AS asset_count,
    latest_parse_job.id::text AS parse_job_id,
    latest_parse_job.status AS parse_status,
    document.created_at::text AS created_at,
    document.updated_at::text AS updated_at
FROM ai_document document
LEFT JOIN ai_document_asset asset ON asset.document_id = document.id
LEFT JOIN LATERAL (
    SELECT id, status
    FROM ai_parse_job parse_job
    WHERE parse_job.document_id = document.id
    ORDER BY parse_job.created_at DESC
    LIMIT 1
) latest_parse_job ON true
WHERE document.tenant_id = CAST(:tenant_id AS uuid)
  AND document.id = CAST(:document_id AS uuid)
  AND document.status <> 'deleted'
GROUP BY document.id, latest_parse_job.id, latest_parse_job.status
"""

VECTOR_COLLECTION_SQL = """
SELECT
    collection.id::text AS id,
    collection.collection_name,
    collection.model_profile_id::text AS model_profile_id,
    profile.model_name,
    collection.dimension,
    collection.metric_type,
    collection.index_type,
    collection.status,
    collection.metadata,
    count(embedding.id)::bigint AS embedding_count,
    max(embedding.created_at)::text AS last_embedding_at,
    collection.created_at::text AS created_at
FROM ai_vector_collection collection
LEFT JOIN ai_model_profile profile ON profile.id = collection.model_profile_id
LEFT JOIN ai_embedding embedding ON embedding.vector_collection_id = collection.id
WHERE (collection.tenant_id = CAST(:tenant_id AS uuid) OR collection.tenant_id IS NULL)
GROUP BY collection.id, profile.model_name
ORDER BY collection.created_at DESC
LIMIT 100
"""

VECTOR_COLLECTION_BY_ID_SQL = """
SELECT
    collection.id::text AS id,
    collection.collection_name,
    collection.model_profile_id::text AS model_profile_id,
    profile.model_name,
    collection.dimension,
    collection.metric_type,
    collection.index_type,
    collection.status,
    collection.metadata,
    count(embedding.id)::bigint AS embedding_count,
    max(embedding.created_at)::text AS last_embedding_at,
    collection.created_at::text AS created_at
FROM ai_vector_collection collection
LEFT JOIN ai_model_profile profile ON profile.id = collection.model_profile_id
LEFT JOIN ai_embedding embedding ON embedding.vector_collection_id = collection.id
WHERE (collection.tenant_id = CAST(:tenant_id AS uuid) OR collection.tenant_id IS NULL)
  AND collection.id = CAST(:collection_id AS uuid)
GROUP BY collection.id, profile.model_name
"""
