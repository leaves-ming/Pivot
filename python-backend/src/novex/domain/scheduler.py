from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, Field


class JobContract(BaseModel):
    queue: str
    job_type: str
    worker_id: str


class RetryPolicy(BaseModel):
    max_retries: int
    retry_after_seconds: int


class JobRecord(BaseModel):
    id: str
    tenant_id: Optional[str]
    job_type: str
    queue: str
    status: str
    retry_count: int
    max_retries: int
    locked_by: Optional[str]
    heartbeat_recorded: bool
    payload: dict[str, Any] = Field(default_factory=dict)


class DeadLetterRecord(BaseModel):
    id: str
    job_id: str
    reason: str


class JobSmokeResult(BaseModel):
    contract: JobContract
    reserved_job_types: list[str]
    retry_policy: RetryPolicy
    enqueued: JobRecord
    claimed: JobRecord
    completed: JobRecord
    retry_job: JobRecord
    dead_letter_job: JobRecord
    dead_letter: DeadLetterRecord
