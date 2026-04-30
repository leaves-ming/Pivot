from __future__ import annotations

from typing import Any, Literal, Optional

from pydantic import BaseModel, Field

ParseStatus = Literal["succeeded", "unsupported", "failed"]


class ParserJobAsset(BaseModel):
    id: str
    storage_uri: str
    mime_type: Optional[str] = None
    filename: Optional[str] = None
    size_bytes: Optional[int] = None


class ClaimedParserJob(BaseModel):
    id: str
    tenant_id: str
    document_id: str
    input_asset: ParserJobAsset
    parser_type: str
    payload: dict[str, Any]


class ParserJobAck(BaseModel):
    job_id: str
    parse_job_id: str
    status: str
    output_asset_id: Optional[str] = None


class ClaimParserJobRequest(BaseModel):
    worker_id: str
    queue: str = "default"
    job_type: str = "parser_job"


class WorkerIdRequest(BaseModel):
    worker_id: str


class TextBlock(BaseModel):
    index: int
    text: str
    page_no: Optional[int] = None
    bbox: Optional[dict[str, float]] = None
    section_path: Optional[str] = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class ParseResult(BaseModel):
    status: ParseStatus
    parser_type: str
    source_uri: str
    mime_type: Optional[str] = None
    job_id: Optional[str] = None
    tenant_id: Optional[str] = None
    document_id: Optional[str] = None
    text: str = ""
    blocks: list[TextBlock] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)
    error_message: Optional[str] = None


class UploadParserResultRequest(BaseModel):
    worker_id: str
    result: ParseResult


class FailParserJobRequest(BaseModel):
    worker_id: str
    error_message: str
    retryable: Optional[bool] = True


class SysParserJobRecord(BaseModel):
    id: str
    tenant_id: str
    retry_count: int
    max_retries: int
    payload: dict[str, Any]


class ParseJobRecord(BaseModel):
    id: str
    tenant_id: str
    document_id: str
    parser_type: str


class PreparedChunk(BaseModel):
    chunk_index: int
    content: str
    token_count: int
    page_no: Optional[int] = None
    bbox: Optional[dict[str, float]] = None
    section_path: Optional[str] = None
    hash: str
    metadata: dict[str, Any] = Field(default_factory=dict)
