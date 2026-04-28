from __future__ import annotations

from typing import Any, Dict, Optional

from pydantic import BaseModel


class AgentRunSummary(BaseModel):
    id: str
    tenant_id: str
    agent_id: str
    run_id: str
    status: str
    intent: str
    input: Dict[str, Any]
    output: Dict[str, Any]
    current_step: int
    final_answer: Optional[str]
    pending_action: Dict[str, Any]
    created_at: str
    updated_at: str
    finished_at: Optional[str]


class AgentTraceEvent(BaseModel):
    id: str
    agent_run_id: str
    run_id: str
    step_id: Optional[str]
    sequence_no: int
    event_type: str
    payload: Dict[str, Any]
    created_at: str


class AgentRunDetail(BaseModel):
    run: AgentRunSummary
    trace: list[AgentTraceEvent]


class AgentQueueRun(BaseModel):
    id: str
    tenant_id: str
    agent_run_id: str
    run_id: str
    queue: str
    status: str
    priority: int
    attempt_count: int
    max_attempts: int
    locked_by: Optional[str]
    locked_at: Optional[str]
    heartbeat_at: Optional[str]
    completed_at: Optional[str]
    error_message: Optional[str]
    payload: Dict[str, Any]
    created_at: str
    updated_at: str


class AgentSummary(BaseModel):
    id: str
    code: str
    name: str
    description: Optional[str]
    system_prompt: str
    enabled: bool
    memory_policy: Dict[str, Any]
    budget_policy: Dict[str, Any]
    model_route_policy: Dict[str, Any]
    tool_count: int
    skill_count: int
    created_at: str
    updated_at: str


class AgentBudget(BaseModel):
    max_steps: int = 8
    max_tool_calls: int = 3
    max_cost_cents: Optional[int] = 100
    max_latency_ms: Optional[int] = 30_000


class IntentRoute(BaseModel):
    intent: str
    confidence: float
    reason: str


class ApprovalRequest(BaseModel):
    run_id: str
    step_id: str
    tool_code: str
    tool_input: Dict[str, Any]
    risk_level: str
    resume_token: str


class ApprovalQueueItem(BaseModel):
    id: str
    tenant_id: str
    agent_id: str
    agent_code: str
    agent_name: str
    run_id: str
    agent_run_id: str
    status: str
    intent: str
    pending_action: Dict[str, Any]
    pause_id: Optional[str]
    step_id: Optional[str]
    pause_reason: Optional[str]
    requested_input_schema: Dict[str, Any]
    expires_at: Optional[str]
    requested_at: str
    updated_at: str


class CreateAgentRunRequest(BaseModel):
    agent_id: Optional[str] = None
    input: str
    intent: Optional[str] = None
    intent_router: Optional[str] = None
    tool_code: Optional[str] = None
    tool_input: Optional[Dict[str, Any]] = None
    budget: Optional[AgentBudget] = None


class CreateAgentRunResponse(BaseModel):
    detail: AgentRunDetail
    intent: IntentRoute
    tool_response: Optional[Dict[str, Any]]
    approval_request: Optional[ApprovalRequest]


class ResumeAgentRunRequest(BaseModel):
    approved: bool
    resume_token: Optional[str] = None
    note: Optional[str] = None


class ResumeAgentRunResponse(BaseModel):
    detail: AgentRunDetail
    tool_response: Optional[Dict[str, Any]]


class CancelAgentRunResponse(BaseModel):
    detail: AgentRunDetail


class ProviderCallLeaseSummary(BaseModel):
    id: str
    tenant_id: str
    run_id: str
    agent_run_id: Optional[str]
    step_id: Optional[str]
    model_profile_id: Optional[str]
    provider_type: str
    provider_request_id: Optional[str]
    lease_owner: str
    status: str
    heartbeat_at: str
    expires_at: str
    cancel_requested_at: Optional[str]
    completed_at: Optional[str]
    error_message: Optional[str]
    metadata: Dict[str, Any]
    created_at: str
    updated_at: str


class ExpireProviderCallLeasesResponse(BaseModel):
    expired_count: int


class CancelProviderCallLeaseResponse(BaseModel):
    lease: ProviderCallLeaseSummary
