from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel


class RunSummary(BaseModel):
    id: str
    run_type: str
    status: str
    trace_id: str


class RunRecord(BaseModel):
    id: str
    tenant_id: str
    run_type: str
    status: str
    trace_id: str


class RunStepRecord(BaseModel):
    id: str
    run_id: str
    parent_step_id: Optional[str]
    step_type: str
    status: str


class RunEventRecord(BaseModel):
    id: str
    run_id: str
    step_id: Optional[str]
    sequence_no: int
    event_type: str


class RunGraph(BaseModel):
    run: RunRecord
    steps: list[RunStepRecord]
    events: list[RunEventRecord]


class TraceBundleSummary(BaseModel):
    id: str
    tenant_id: str
    run_id: str
    trace_id: str
    bundle_type: str
    status: str
    summary: dict[str, Any]
    captured_at: str
    updated_at: str


class TraceBundleDetail(TraceBundleSummary):
    graph: dict[str, Any]
    retention_policy: dict[str, Any]
    captured_by: Optional[str]


class TraceReplaySummary(BaseModel):
    id: str
    tenant_id: str
    trace_bundle_id: str
    source_run_id: str
    replay_run_id: Optional[str]
    status: str
    config: dict[str, Any]
    result: dict[str, Any]
    requested_by: Optional[str]
    started_at: Optional[str]
    finished_at: Optional[str]
    created_at: str
    updated_at: str


class EvalCaptureSummary(BaseModel):
    id: str
    tenant_id: str
    trace_bundle_id: str
    eval_dataset_id: Optional[str]
    eval_case_id: Optional[str]
    eval_run_id: Optional[str]
    capture_type: str
    status: str
    input: dict[str, Any]
    expected: dict[str, Any]
    metadata: dict[str, Any]
    created_by: Optional[str]
    applied_at: Optional[str]
    created_at: str
    updated_at: str


class CreateTraceReplayRequest(BaseModel):
    config: Any = None


class CreateEvalCaptureRequest(BaseModel):
    eval_dataset_id: Optional[str] = None
    eval_case_id: Optional[str] = None
    eval_run_id: Optional[str] = None
    capture_type: Optional[str] = None
    expected: Any = None
    metadata: Any = None
