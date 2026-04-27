from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, Field


class EvalDatasetSummary(BaseModel):
    id: str
    code: str
    name: str
    description: Optional[str]
    case_count: int
    run_count: int
    latest_run_status: Optional[str]
    created_at: str
    updated_at: str


class EvalCaseSummary(BaseModel):
    id: str
    eval_dataset_id: str
    case_type: str
    input: dict[str, Any]
    expected: dict[str, Any]
    metadata: dict[str, Any]
    review_status: str
    reviewed_by: Optional[str]
    reviewed_at: Optional[str]
    review_note: Optional[str]
    created_at: str


class EvalRunSummary(BaseModel):
    id: str
    eval_dataset_id: str
    dataset_code: str
    status: str
    summary: dict[str, Any]
    created_by: Optional[str]
    result_count: int
    passed_count: int
    failed_count: int
    created_at: str
    finished_at: Optional[str]


class EvalResultSummary(BaseModel):
    id: str
    eval_run_id: str
    eval_case_id: str
    case_type: str
    status: str
    metrics: dict[str, Any]
    output: dict[str, Any]
    error_message: Optional[str]
    created_at: str


class EvalRunDetail(BaseModel):
    run: EvalRunSummary
    results: list[EvalResultSummary]


class EvalMetricTrendPoint(BaseModel):
    bucket_date: str
    run_count: int
    average_score: Optional[float]
    passed_count: int
    failed_count: int


class EvalReportExport(BaseModel):
    run: EvalRunSummary
    results: list[EvalResultSummary]
    format: str
    generated_at: str
    summary: dict[str, Any]


class DeletedEvalResource(BaseModel):
    id: str
    deleted: bool


class CreateEvalDatasetRequest(BaseModel):
    code: str
    name: str
    description: Optional[str] = None


class UpdateEvalDatasetRequest(BaseModel):
    code: Optional[str] = None
    name: Optional[str] = None
    description: Optional[str] = None


class CreateEvalCaseRequest(BaseModel):
    case_type: str
    input: dict[str, Any]
    expected: dict[str, Any]
    metadata: Optional[dict[str, Any]] = None


class UpdateEvalCaseRequest(BaseModel):
    case_type: Optional[str] = None
    input: Optional[dict[str, Any]] = None
    expected: Optional[dict[str, Any]] = None
    metadata: Optional[dict[str, Any]] = None


class ReviewEvalCaseRequest(BaseModel):
    review_status: str
    review_note: Optional[str] = None


class CreateEvalCaseFromFeedbackRequest(BaseModel):
    feedback_id: str
    case_type: Optional[str] = None
    expected: Optional[dict[str, Any]] = None
    metadata: Optional[dict[str, Any]] = None


class CreateEvalRunRequest(BaseModel):
    eval_dataset_id: str
    eval_case_ids: list[str] = Field(default_factory=list)
    config: Optional[dict[str, Any]] = None


class EvalCaseExecution(BaseModel):
    status: str
    metrics: dict[str, Any]
    output: dict[str, Any]
    error_message: Optional[str] = None
