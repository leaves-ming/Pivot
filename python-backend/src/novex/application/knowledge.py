from __future__ import annotations

import hashlib
import mimetypes
from pathlib import Path
from uuid import uuid4

from pivot.api.errors import ApiError
from pivot.domain.knowledge import (
    ConversationMessage,
    ConversationSummary,
    CreateConversationRequest,
    CreateDatasetRequest,
    CreateDocumentRequest,
    DatasetAclGrant,
    DatasetSummary,
    DocumentSummary,
    KnowledgeUploadResponse,
    ModelProfileRef,
    ModelUsage,
    ParseJobStatus,
    RagAskRequest,
    RagAskResponse,
    RagCitation,
    RagFeedbackHooks,
    RagFeedbackRequest,
    RagFeedbackResponse,
    RagRetrievalSummary,
    RetrievalHit,
    RetrievalTestRequest,
    RetrievalTestResponse,
    UpdateDatasetRequest,
    UploadDocumentRequest,
    VectorCollectionRow,
    VectorCollectionStatus,
)
from pivot.domain.model import (
    ModelProfileRef as ProviderModelProfileRef,
)
from pivot.domain.model import (
    ModelRequest as ProviderModelRequest,
)
from pivot.domain.model import (
    ModelTenantContext,
)
from pivot.domain.model import (
    ModelUsage as ProviderModelUsage,
)
from pivot.infrastructure.providers.model import (
    DeterministicModelProviderAdapter,
    ModelProviderAdapter,
)
from pivot.infrastructure.repositories.knowledge import KnowledgeRepository

PROMPT_VERSION = "python-rag-answer-v1"
VALID_FEEDBACK_TYPES = {"useful", "not_useful", "citation_issue", "quiz_issue"}


class KnowledgeApplicationService:
    def __init__(
        self,
        repository: KnowledgeRepository,
        provider_adapter: ModelProviderAdapter | None = None,
    ) -> None:
        self.repository = repository
        self.provider_adapter = provider_adapter or DeterministicModelProviderAdapter()

    async def list_datasets(self, user_id: str) -> list[DatasetSummary]:
        return await self.repository.list_datasets(user_id)

    async def create_dataset(
        self,
        user_id: str,
        request: CreateDatasetRequest,
    ) -> DatasetSummary:
        name = _required_text(request.name, "name")
        visibility = _normalize_visibility(request.visibility)
        return await self.repository.create_dataset(
            user_id=user_id,
            name=name,
            description=request.description,
            visibility=visibility,
        )

    async def update_dataset(
        self,
        dataset_id: str,
        request: UpdateDatasetRequest,
    ) -> DatasetSummary:
        current = await self.dataset_by_id(dataset_id)
        name = _required_text(request.name, "name") if request.name is not None else current.name
        description = (
            request.description if request.description is not None else current.description
        )
        visibility = (
            _normalize_visibility(request.visibility)
            if request.visibility is not None
            else current.visibility
        )
        status = (
            _normalize_dataset_status(request.status)
            if request.status is not None
            else current.status
        )
        return await self.repository.update_dataset(
            dataset_id=dataset_id,
            name=name,
            description=description,
            visibility=visibility,
            status=status,
        )

    async def delete_dataset(self, dataset_id: str) -> DatasetSummary:
        return await self.repository.delete_dataset(dataset_id)

    async def dataset_by_id(self, dataset_id: str) -> DatasetSummary:
        dataset = await self.repository.dataset_by_id(dataset_id)
        if dataset is None:
            raise ApiError.not_found("dataset_not_found", "dataset was not found")
        return dataset

    async def list_dataset_acl(self, dataset_id: str) -> list[DatasetAclGrant]:
        return await self.repository.list_dataset_acl(dataset_id)

    async def list_documents(self, dataset_id: str) -> list[DocumentSummary]:
        return await self.repository.list_documents(dataset_id)

    async def create_document(
        self,
        user_id: str,
        dataset_id: str,
        request: CreateDocumentRequest,
    ) -> DocumentSummary:
        title = _required_text(request.title, "title")
        status = "uploaded" if request.source_uri and request.source_uri.strip() else "draft"
        return await self.repository.create_document(
            user_id=user_id,
            dataset_id=dataset_id,
            title=title,
            source_uri=request.source_uri,
            status=status,
            metadata=request.metadata or {},
        )

    async def upload_document(
        self,
        *,
        user_id: str,
        request: UploadDocumentRequest,
        asset_store_dir: str,
        max_upload_bytes: int,
    ) -> KnowledgeUploadResponse:
        dataset_id = _required_text(request.dataset_id, "dataset_id")
        filename = _safe_filename(request.filename)
        content = _validated_upload_content(request.content, max_upload_bytes)
        mime_type = _upload_mime_type(filename, request.mime_type)
        document_id = str(uuid4())
        asset_id = str(uuid4())
        parse_job_id = str(uuid4())
        title = _upload_title(request.title, filename)
        sha256 = hashlib.sha256(content).hexdigest()
        storage_uri = _write_upload_asset(
            asset_store_dir=asset_store_dir,
            tenant_id=self.repository.tenant_id,
            document_id=document_id,
            asset_id=asset_id,
            filename=filename,
            content=content,
        )
        return await self.repository.create_uploaded_document(
            user_id=user_id,
            dataset_id=dataset_id,
            document_id=document_id,
            asset_id=asset_id,
            parse_job_id=parse_job_id,
            title=title,
            filename=filename,
            mime_type=mime_type,
            size_bytes=len(content),
            storage_uri=storage_uri,
            sha256=sha256,
        )

    async def document_by_id(self, document_id: str) -> DocumentSummary:
        document = await self.repository.document_by_id(document_id)
        if document is None:
            raise ApiError.not_found("document_not_found", "document was not found")
        return document

    async def delete_document(self, document_id: str) -> DocumentSummary:
        return await self.repository.delete_document(document_id)

    async def parse_job_by_id(self, parse_job_id: str) -> ParseJobStatus:
        parse_job = await self.repository.parse_job_by_id(parse_job_id)
        if parse_job is None:
            raise ApiError.not_found("parse_job_not_found", "parse job was not found")
        return parse_job

    async def document_dataset_id(self, document_id: str) -> str:
        dataset_id = await self.repository.document_dataset_id(document_id)
        if dataset_id is None:
            raise ApiError.not_found("document_not_found", "document was not found")
        return dataset_id

    async def vector_collection_rows(self) -> list[VectorCollectionRow]:
        return await self.repository.vector_collection_rows()

    async def vector_collection_by_id(
        self,
        collection_id: str,
    ) -> VectorCollectionRow | None:
        return await self.repository.vector_collection_by_id(collection_id)

    async def vector_collection_statuses(self) -> list[VectorCollectionStatus]:
        rows = await self.vector_collection_rows()
        return [
            VectorCollectionStatus(
                **row.model_dump(),
                milvus_configured=False,
                milvus_status="not_configured",
                milvus_message="MILVUS_URL is not configured",
            )
            for row in rows
        ]

    async def retrieval_test(
        self,
        *,
        user_id: str,
        role_codes: list[str],
        request: RetrievalTestRequest,
    ) -> RetrievalTestResponse:
        query = _required_text(request.query, "query")
        top_k = _top_k(request.top_k)
        rerank_enabled = True if request.rerank is None else bool(request.rerank)
        allowed_dataset_ids = await self.repository.allowed_dataset_ids(
            user_id=user_id,
            role_codes=role_codes,
            requested_dataset_ids=_unique_texts(request.dataset_ids),
        )
        requested_count = len(_unique_texts(request.dataset_ids))
        if requested_count and len(allowed_dataset_ids) != requested_count:
            raise ApiError.permission_denied("dataset access denied")
        if not allowed_dataset_ids:
            return RetrievalTestResponse(
                query=query,
                top_k=top_k,
                rerank_enabled=rerank_enabled,
                vector_status="skipped_no_allowed_dataset",
                vector_error=None,
                vector_hit_count=0,
                keyword_hit_count=0,
                recorded_hit_count=0,
                hits=[],
            )
        embedding_profile = await self.repository.resolve_model_profile(
            task="rag.embedding",
            model_kind="embedding",
        )
        vector_hits: list[RetrievalHit] = []
        vector_status = "not_configured"
        vector_error = None
        embedding_model_profile = None
        if embedding_profile is not None:
            embedding_model_profile = _knowledge_profile_ref(embedding_profile.profile)
            try:
                embedding_response = await self.provider_adapter.invoke(
                    embedding_profile.profile,
                    ProviderModelRequest(
                        tenant=ModelTenantContext(
                            tenant_id=self.repository.tenant_id,
                            user_id=user_id,
                            roles=role_codes,
                        ),
                        task="rag.embedding",
                        kind="Embedding",
                        capabilities=["EmbeddingBatch"],
                        input={"Embeddings": {"texts": [query]}},
                    ),
                )
                await self.repository.record_model_usage(
                    profile=embedding_response.profile,
                    task="rag.embedding",
                    input_units=embedding_response.usage.input_units,
                    output_units=embedding_response.usage.output_units,
                    estimated_cost=embedding_response.usage.estimated_cost,
                    latency_ms=embedding_response.latency_ms,
                    metadata={"source": "rag.retrieval"},
                )
                vector_hits = await self.repository.vector_retrieval(
                    query=query,
                    dataset_ids=allowed_dataset_ids,
                    model_profile_id=embedding_profile.profile.model_profile_id,
                    limit=top_k,
                )
                vector_status = "db_evidence" if vector_hits else "no_vector_hits"
            except Exception as error:
                vector_status = "provider_error"
                vector_error = str(error)

        keyword_hits = await self.repository.keyword_retrieval(
            query=query,
            dataset_ids=allowed_dataset_ids,
            limit=top_k,
        )
        hits = _merge_retrieval_hits(vector_hits, keyword_hits, top_k * 3)
        rerank_profile = None
        if rerank_enabled and hits:
            resolved_rerank = await self.repository.resolve_model_profile(
                task="rag.rerank",
                model_kind="rerank",
            )
            if resolved_rerank is not None:
                rerank_profile = _knowledge_profile_ref(resolved_rerank.profile)
                rerank_response = await self.provider_adapter.invoke(
                    resolved_rerank.profile,
                    ProviderModelRequest(
                        tenant=ModelTenantContext(
                            tenant_id=self.repository.tenant_id,
                            user_id=user_id,
                            roles=role_codes,
                        ),
                        task="rag.rerank",
                        kind="Rerank",
                        capabilities=["Rerank"],
                        input={
                            "Rerank": {
                                "query": query,
                                "documents": [hit.content for hit in hits],
                            }
                        },
                    ),
                )
                scores = _rerank_scores(rerank_response.output, len(hits))
                reranked_hits: list[RetrievalHit] = []
                for index, hit in enumerate(hits):
                    reranked_hits.append(hit.model_copy(update={"rerank_score": scores[index]}))
                hits = reranked_hits
                await self.repository.record_model_usage(
                    profile=rerank_response.profile,
                    task="rag.rerank",
                    input_units=rerank_response.usage.input_units,
                    output_units=rerank_response.usage.output_units,
                    estimated_cost=rerank_response.usage.estimated_cost,
                    latency_ms=rerank_response.latency_ms,
                    metadata={"source": "rag.retrieval"},
                )
        hits = _rank_hits(hits, top_k)
        recorded_count = await self.repository.record_retrieval_hits(
            query=query,
            hits=hits,
            source="hybrid" if vector_hits else "keyword",
            model_profile_id=(
                rerank_profile.model_profile_id
                if rerank_profile is not None
                else (
                    embedding_model_profile.model_profile_id
                    if embedding_model_profile is not None
                    else None
                )
            ),
        )
        return RetrievalTestResponse(
            query=query,
            top_k=top_k,
            rerank_enabled=rerank_enabled,
            embedding_model_profile=embedding_model_profile,
            rerank_model_profile=rerank_profile,
            vector_status=vector_status,
            vector_error=vector_error,
            vector_hit_count=len(vector_hits),
            keyword_hit_count=len(keyword_hits),
            recorded_hit_count=recorded_count,
            hits=hits,
        )

    async def ask(
        self,
        *,
        user_id: str,
        role_codes: list[str],
        request: RagAskRequest,
    ) -> RagAskResponse:
        question = _required_text(request.question, "question")
        retrieval = await self.retrieval_test(
            user_id=user_id,
            role_codes=role_codes,
            request=RetrievalTestRequest(
                query=question,
                dataset_ids=request.dataset_ids,
                top_k=request.top_k,
                rerank=request.rerank,
            ),
        )
        citations = _citations(retrieval.hits)
        answer = _answer(question, citations)
        model_profile = ModelProfileRef()
        usage = ModelUsage(input_units=len(question), output_units=len(answer))
        resolved_answer = await self.repository.resolve_model_profile(
            task="rag.answer",
            model_kind="llm",
        )
        if resolved_answer is not None:
            answer_response = await self.provider_adapter.invoke(
                resolved_answer.profile,
                ProviderModelRequest(
                    tenant=ModelTenantContext(
                        tenant_id=self.repository.tenant_id,
                        user_id=user_id,
                        roles=role_codes,
                    ),
                    task="rag.answer",
                    kind="Llm",
                    capabilities=["Streaming", "JsonMode"],
                    input={
                        "Messages": [
                            {"role": "System", "content": _answer_system_prompt()},
                            {
                                "role": "User",
                                "content": _answer_prompt(question, citations),
                            },
                        ]
                    },
                ),
            )
            model_profile = _knowledge_profile_ref(answer_response.profile)
            usage = _knowledge_usage(answer_response.usage, fallback_answer=answer)
            await self.repository.record_model_usage(
                profile=answer_response.profile,
                task="rag.answer",
                input_units=answer_response.usage.input_units,
                output_units=answer_response.usage.output_units,
                estimated_cost=answer_response.usage.estimated_cost,
                latency_ms=answer_response.latency_ms,
                metadata={"source": "rag.answer", "prompt_version": PROMPT_VERSION},
            )
        run = await self.repository.create_rag_run(
            user_id=user_id,
            question=question,
            answer=answer,
            dataset_ids=[citation.dataset_id for citation in citations],
            citation_count=len(citations),
        )
        conversation_id = await self.repository.resolve_or_create_conversation(
            user_id=user_id,
            conversation_id=request.conversation_id,
            title=question,
            metadata={"source": "rag.ask"},
        )
        if conversation_id is None:
            raise ApiError.not_found("conversation_not_found", "conversation was not found")
        await self.repository.insert_conversation_messages(
            conversation_id=conversation_id,
            run_id=str(run["run_id"]),
            rag_run_id=str(run["rag_run_id"]),
            question=question,
            answer=answer,
            citations=[citation.model_dump() for citation in citations],
        )
        return RagAskResponse(
            question=question,
            answer=answer,
            citations=citations,
            conversation_id=conversation_id,
            run_id=str(run["run_id"]),
            rag_run_id=str(run["rag_run_id"]),
            trace_id=str(run["trace_id"]),
            prompt_version=PROMPT_VERSION,
            model_profile=model_profile,
            usage=usage,
            latency_ms=0,
            retrieval=RagRetrievalSummary(
                top_k=retrieval.top_k,
                rerank_enabled=retrieval.rerank_enabled,
                vector_status=retrieval.vector_status,
                vector_error=retrieval.vector_error,
                vector_hit_count=retrieval.vector_hit_count,
                keyword_hit_count=retrieval.keyword_hit_count,
                recorded_hit_count=retrieval.recorded_hit_count,
                returned_hit_count=len(retrieval.hits),
            ),
            feedback=RagFeedbackHooks(
                rag_run_id=str(run["rag_run_id"]),
                useful_url=f"/api/admin/knowledge/rag-runs/{run['rag_run_id']}/feedback",
                citation_issue_url=(
                    f"/api/admin/knowledge/rag-runs/{run['rag_run_id']}/feedback"
                    "?type=citation_issue"
                ),
            ),
        )

    async def list_conversations(self) -> list[ConversationSummary]:
        return await self.repository.list_conversations()

    async def create_conversation(
        self,
        *,
        user_id: str,
        request: CreateConversationRequest,
    ) -> ConversationSummary:
        conversation_id = await self.repository.create_conversation(
            user_id=user_id,
            title=_conversation_title(request.title or "New conversation"),
            metadata=request.metadata or {},
        )
        conversation = await self.repository.conversation_by_id(conversation_id)
        if conversation is None:
            raise ApiError.not_found("conversation_not_found", "conversation was not found")
        return conversation

    async def conversation_messages(
        self,
        conversation_id: str,
    ) -> list[ConversationMessage]:
        if not await self.repository.conversation_exists(conversation_id):
            raise ApiError.not_found("conversation_not_found", "conversation was not found")
        return await self.repository.conversation_messages(conversation_id)

    async def record_rag_feedback(
        self,
        *,
        user_id: str,
        rag_run_id: str,
        request: RagFeedbackRequest,
    ) -> RagFeedbackResponse:
        feedback_type = _feedback_type(request.feedback_type, request.useful)
        response = await self.repository.record_rag_feedback(
            user_id=user_id,
            rag_run_id=rag_run_id,
            feedback={
                "type": feedback_type,
                "useful": request.useful,
                "citation_labels": _unique_texts(request.citation_labels),
                "comment": request.comment,
                "metadata": request.metadata or {},
            },
        )
        if response is None:
            raise ApiError.not_found("rag_run_not_found", "rag run was not found")
        return response


def _required_text(value: str, field: str) -> str:
    trimmed = value.strip()
    if not trimmed:
        raise ApiError.bad_request("invalid_request", f"{field} is required")
    return trimmed


def _validated_upload_content(content: bytes, max_upload_bytes: int) -> bytes:
    if not content:
        raise ApiError.bad_request("missing_file", "file is required")
    if len(content) > max_upload_bytes:
        raise ApiError.bad_request("upload_too_large", "upload exceeds max size")
    return content


def _safe_filename(filename: str | None) -> str:
    value = Path((filename or "upload.bin").strip() or "upload.bin").name
    return value or "upload.bin"


def _upload_title(title: str | None, filename: str) -> str:
    if title is not None and title.strip():
        return title.strip()
    return filename


def _upload_mime_type(filename: str, explicit_mime_type: str | None) -> str:
    if explicit_mime_type is not None and explicit_mime_type.strip():
        return explicit_mime_type.strip()
    guessed, _ = mimetypes.guess_type(filename)
    return guessed or "application/octet-stream"


def _write_upload_asset(
    *,
    asset_store_dir: str,
    tenant_id: str,
    document_id: str,
    asset_id: str,
    filename: str,
    content: bytes,
) -> str:
    directory = Path(asset_store_dir).expanduser() / tenant_id / document_id
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{asset_id}-{filename}"
    path.write_bytes(content)
    return f"file://{path.resolve()}"


def _normalize_visibility(value: str | None) -> str:
    normalized = (value or "private").strip()
    if normalized in {"private", "tenant", "public"}:
        return normalized
    raise ApiError.bad_request("invalid_visibility", f"unsupported visibility: {normalized}")


def _normalize_dataset_status(value: str | None) -> str:
    normalized = (value or "draft").strip()
    if normalized in {"draft", "active", "archived", "deleted"}:
        return normalized
    raise ApiError.bad_request(
        "invalid_dataset_status",
        f"unsupported dataset status: {normalized}",
    )


def _top_k(value: int | None) -> int:
    return max(1, min(value or 8, 20))


def _unique_texts(values: list[str]) -> list[str]:
    seen: set[str] = set()
    normalized: list[str] = []
    for value in values:
        item = value.strip()
        if item and item not in seen:
            seen.add(item)
            normalized.append(item)
    return normalized


def _citations(hits: list[RetrievalHit]) -> list[RagCitation]:
    citations: list[RagCitation] = []
    for index, hit in enumerate(hits, start=1):
        citations.append(
            RagCitation(
                index=index,
                label=f"[{index}]",
                chunk_id=hit.chunk_id,
                dataset_id=hit.dataset_id,
                document_id=hit.document_id,
                document_title=hit.document_title,
                page_no=hit.page_no,
                section_path=hit.section_path,
                snippet=hit.content[:360],
                rank=hit.rank,
                sources=hit.sources,
                vector_score=hit.vector_score,
                keyword_score=hit.keyword_score,
                hybrid_score=hit.hybrid_score,
                rerank_score=hit.rerank_score,
            )
        )
    return citations


def _knowledge_profile_ref(profile: ProviderModelProfileRef) -> ModelProfileRef:
    return ModelProfileRef(
        provider_type=profile.provider_type,
        deployment_id=profile.deployment_id,
        model_profile_id=profile.model_profile_id,
        model_name=profile.model_name,
    )


def _knowledge_usage(
    usage: ProviderModelUsage,
    *,
    fallback_answer: str,
) -> ModelUsage:
    return ModelUsage(
        input_units=usage.input_units,
        output_units=usage.output_units or len(fallback_answer),
        estimated_cost=str(usage.estimated_cost or 0),
    )


def _merge_retrieval_hits(
    vector_hits: list[RetrievalHit],
    keyword_hits: list[RetrievalHit],
    limit: int,
) -> list[RetrievalHit]:
    merged: dict[str, RetrievalHit] = {}
    for hit in [*vector_hits, *keyword_hits]:
        existing = merged.get(hit.chunk_id)
        if existing is None:
            merged[hit.chunk_id] = hit
            continue
        sources = sorted({*existing.sources, *hit.sources})
        vector_score = existing.vector_score
        if hit.vector_score is not None:
            vector_score = max(vector_score or 0.0, hit.vector_score)
        keyword_score = existing.keyword_score
        if hit.keyword_score is not None:
            keyword_score = max(keyword_score or 0.0, hit.keyword_score)
        merged[hit.chunk_id] = existing.model_copy(
            update={
                "sources": sources,
                "vector_score": vector_score,
                "keyword_score": keyword_score,
                "hybrid_score": _hybrid_score(vector_score, keyword_score),
            }
        )
    return _rank_hits(list(merged.values()), limit)


def _rank_hits(hits: list[RetrievalHit], limit: int) -> list[RetrievalHit]:
    ranked = sorted(
        hits,
        key=lambda hit: (
            hit.rerank_score if hit.rerank_score is not None else hit.hybrid_score,
            hit.vector_score or 0.0,
            hit.keyword_score or 0.0,
        ),
        reverse=True,
    )[:limit]
    return [hit.model_copy(update={"rank": index}) for index, hit in enumerate(ranked, start=1)]


def _hybrid_score(vector_score: float | None, keyword_score: float | None) -> float:
    return (vector_score or 0.0) * 0.7 + (keyword_score or 0.0) * 0.3


def _rerank_scores(output: dict[str, object] | str, count: int) -> list[float]:
    if isinstance(output, dict):
        payload = output.get("Rerank")
        if isinstance(payload, dict):
            scores = payload.get("scores")
            if isinstance(scores, list):
                parsed = [float(score) for score in scores[:count]]
                if len(parsed) < count:
                    parsed.extend([0.0] * (count - len(parsed)))
                return parsed
    return [0.0] * count


def _answer_system_prompt() -> str:
    return (
        "Answer using only the provided citations. Preserve citation labels when evidence is used."
    )


def _answer_prompt(question: str, citations: list[RagCitation]) -> str:
    evidence = "\n".join(
        f"{citation.label} {citation.document_title}: {citation.snippet}" for citation in citations
    )
    return f"Question: {question}\nEvidence:\n{evidence or 'No evidence.'}"


def _answer(question: str, citations: list[RagCitation]) -> str:
    if not citations:
        return f"No matching knowledge chunks were found for: {question}"
    evidence = " ".join(f"{citation.label} {citation.snippet}" for citation in citations[:3])
    return f"{question} {evidence}"


def _conversation_title(value: str) -> str:
    title = _required_text(value, "title")
    return title[:80]


def _feedback_type(value: str | None, useful: bool | None) -> str:
    normalized = (value or ("not_useful" if useful is False else "useful")).strip()
    if normalized in VALID_FEEDBACK_TYPES:
        return normalized
    raise ApiError.bad_request(
        "invalid_rag_feedback",
        f"unsupported feedback type: {normalized}",
    )
