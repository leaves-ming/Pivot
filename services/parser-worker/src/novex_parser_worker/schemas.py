from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field

ParseStatus = Literal["succeeded", "unsupported", "failed"]


class DocumentAsset(BaseModel):
    id: Optional[str] = None
    storage_uri: str
    mime_type: Optional[str] = None
    filename: Optional[str] = None
    size_bytes: Optional[int] = None


class ParserJob(BaseModel):
    id: str
    tenant_id: str
    document_id: str
    input_asset: DocumentAsset
    parser_type: str = "auto"
    payload: Dict[str, Any] = Field(default_factory=dict)


class ClaimJobRequest(BaseModel):
    worker_id: str
    queue: str = "default"
    job_type: str = "parser_job"


class ParseRequest(BaseModel):
    source_uri: str
    mime_type: Optional[str] = None
    filename: Optional[str] = None
    job_id: Optional[str] = None
    tenant_id: Optional[str] = None
    document_id: Optional[str] = None


class TextBlock(BaseModel):
    index: int
    text: str
    page_no: Optional[int] = None
    bbox: Optional[Dict[str, float]] = None
    section_path: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)


class ParseResult(BaseModel):
    status: ParseStatus
    parser_type: str
    source_uri: str
    mime_type: Optional[str] = None
    job_id: Optional[str] = None
    tenant_id: Optional[str] = None
    document_id: Optional[str] = None
    text: str = ""
    blocks: List[TextBlock] = Field(default_factory=list)
    metadata: Dict[str, Any] = Field(default_factory=dict)
    warnings: List[str] = Field(default_factory=list)
    error_message: Optional[str] = None


class UploadParseResultRequest(BaseModel):
    worker_id: str
    result: ParseResult


class FailJobRequest(BaseModel):
    worker_id: str
    error_message: str
    retryable: bool = True


class WorkerRunResult(BaseModel):
    claimed: bool
    job_id: Optional[str] = None
    result: Optional[ParseResult] = None
    error_message: Optional[str] = None
