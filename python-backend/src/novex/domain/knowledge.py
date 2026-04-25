from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, Field


class DatasetSummary(BaseModel):
    id: str
    name: str
    description: Optional[str]
    status: str
    visibility: str
    document_count: int
    created_at: str
    updated_at: str


class CreateDatasetRequest(BaseModel):
    name: str
    description: Optional[str] = None
    visibility: Optional[str] = None


class UpdateDatasetRequest(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    visibility: Optional[str] = None
    status: Optional[str] = None


class DatasetAclGrant(BaseModel):
    id: str
    subject_type: str
    subject_id: str
    permission: str
    effect: str
    inherited: bool


class DocumentSummary(BaseModel):
    id: str
    dataset_id: str
    title: str
    source_uri: Optional[str]
    status: str
    asset_count: int
    parse_job_id: Optional[str]
    parse_status: Optional[str]
    created_at: str
    updated_at: str


class CreateDocumentRequest(BaseModel):
    title: str
    source_uri: Optional[str] = None
    metadata: Optional[dict[str, Any]] = None


class UploadDocumentRequest(BaseModel):
    dataset_id: str
    filename: str
    mime_type: Optional[str] = None
    content: bytes
    title: Optional[str] = None


class ParseJobStatus(BaseModel):
    id: str
    document_id: str
    status: str
    parser_type: str
    input_asset_id: Optional[str]
    output_asset_id: Optional[str]
    error_message: Optional[str]
    retry_count: int
    created_at: str
    updated_at: str


class UploadedDocument(BaseModel):
    id: str
    dataset_id: str
    title: str
    status: str


class UploadedDocumentAsset(BaseModel):
    id: str
    document_id: str
    asset_type: str
    storage_uri: str
    mime_type: Optional[str]
    size_bytes: Optional[int]


class UploadedParseJob(BaseModel):
    id: str
    document_id: str
    status: str
    parser_type: str


class KnowledgeUploadResponse(BaseModel):
    document: UploadedDocument
    asset: UploadedDocumentAsset
    parse_job: UploadedParseJob
    scheduler_job_id: str
    sha256: str


class VectorCollectionRow(BaseModel):
    id: str
    collection_name: str
    model_profile_id: Optional[str]
    model_name: Optional[str]
    dimension: int
    metric_type: str
    index_type: str
    status: str
    metadata: dict[str, Any]
    embedding_count: int
    last_embedding_at: Optional[str]
    created_at: str


class VectorCollectionStatus(VectorCollectionRow):
    milvus_configured: bool
    milvus_status: str
    milvus_message: Optional[str]


class ModelProfileRef(BaseModel):
    provider_type: str = "mock"
    deployment_id: str = "python-deterministic"
    model_profile_id: str = "python-deterministic"
    model_name: str = "python-deterministic-rag"


class ModelUsage(BaseModel):
    input_units: int = 0
    output_units: int = 0
    estimated_cost: str = "0"


class RetrievalTestRequest(BaseModel):
    query: str
    dataset_ids: list[str] = Field(default_factory=list)
    top_k: Optional[int] = None
    rerank: Optional[bool] = None


class RetrievalHit(BaseModel):
    rank: int
    chunk_id: str
    dataset_id: str
    document_id: str
    document_title: str
    content: str
    page_no: Optional[int]
    section_path: Optional[str]
    sources: list[str]
    vector_score: Optional[float]
    keyword_score: Optional[float]
    hybrid_score: float
    rerank_score: Optional[float]


class RetrievalTestResponse(BaseModel):
    query: str
    top_k: int
    rerank_enabled: bool
    embedding_model_profile: Optional[ModelProfileRef] = None
    rerank_model_profile: Optional[ModelProfileRef] = None
    vector_status: str
    vector_error: Optional[str]
    vector_hit_count: int
    keyword_hit_count: int
    recorded_hit_count: int
    hits: list[RetrievalHit]


class RagAskRequest(BaseModel):
    question: str
    dataset_ids: list[str] = Field(default_factory=list)
    conversation_id: Optional[str] = None
    top_k: Optional[int] = None
    rerank: Optional[bool] = None
    streaming: Optional[bool] = None


class RagCitation(BaseModel):
    index: int
    label: str
    chunk_id: str
    dataset_id: str
    document_id: str
    document_title: str
    page_no: Optional[int]
    section_path: Optional[str]
    snippet: str
    rank: int
    sources: list[str]
    vector_score: Optional[float]
    keyword_score: Optional[float]
    hybrid_score: float
    rerank_score: Optional[float]


class RagRetrievalSummary(BaseModel):
    top_k: int
    rerank_enabled: bool
    vector_status: str
    vector_error: Optional[str]
    vector_hit_count: int
    keyword_hit_count: int
    recorded_hit_count: int
    returned_hit_count: int


class RagFeedbackHooks(BaseModel):
    rag_run_id: str
    useful_url: str
    citation_issue_url: str


class RagAskResponse(BaseModel):
    question: str
    answer: str
    citations: list[RagCitation]
    conversation_id: str
    run_id: str
    rag_run_id: str
    trace_id: str
    prompt_version: str
    model_profile: ModelProfileRef
    usage: ModelUsage
    latency_ms: int
    retrieval: RagRetrievalSummary
    feedback: RagFeedbackHooks


class CreateConversationRequest(BaseModel):
    title: Optional[str] = None
    metadata: Optional[dict[str, Any]] = None


class ConversationSummary(BaseModel):
    id: str
    title: str
    status: str
    message_count: int
    created_at: str
    updated_at: str


class ConversationMessage(BaseModel):
    id: str
    conversation_id: str
    run_id: Optional[str]
    rag_run_id: Optional[str]
    role: str
    content: str
    citations: list[dict[str, Any]]
    metadata: dict[str, Any]
    created_at: str


class RagFeedbackRequest(BaseModel):
    feedback_type: Optional[str] = None
    useful: Optional[bool] = None
    citation_labels: list[str] = Field(default_factory=list)
    comment: Optional[str] = None
    metadata: Optional[dict[str, Any]] = None


class RagFeedbackResponse(BaseModel):
    rag_run_id: str
    run_id: str
    trace_id: str
    feedback: dict[str, Any]
