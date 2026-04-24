from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel


class ModelProviderSummary(BaseModel):
    id: str
    provider_type: str
    name: str
    enabled: bool


class ModelRouteSummary(BaseModel):
    id: str
    task: str
    model_kind: str
    model_profile: str
    priority: int


class ModelTenantContext(BaseModel):
    tenant_id: str
    user_id: str
    roles: list[str]


class ModelProfileRef(BaseModel):
    provider_type: str
    deployment_id: str
    model_profile_id: str
    model_name: str


class ResolvedModelProfile(BaseModel):
    profile: ModelProfileRef
    model_kind: str
    cost_spec: dict[str, Any]


class ModelMessage(BaseModel):
    role: str
    content: str


class ModelUsage(BaseModel):
    input_units: int
    output_units: int
    estimated_cost: Optional[float] = None


class ModelRequest(BaseModel):
    tenant: ModelTenantContext
    task: str
    kind: str
    capabilities: list[str]
    input: dict[str, Any]


class ModelResponse(BaseModel):
    profile: ModelProfileRef
    status: str
    output: dict[str, Any] | str
    usage: ModelUsage
    latency_ms: Optional[int] = None


class ModelHealth(BaseModel):
    profile: ModelProfileRef
    status: str
    latency_ms: Optional[int] = None
    message: Optional[str] = None


class UsageWriteSummary(BaseModel):
    id: str
    metric: str
    amount: int


class QuotaCheck(BaseModel):
    policy_id: str
    metric: str
    period: str
    limit_value: int
    used: int
    remaining: int
    allowed: bool


class RateLimitCheck(BaseModel):
    policy_id: str
    key_template: str
    limit_value: int
    window_seconds: int
    used_in_window: int
    remaining: int
    allowed: bool


class UsageSmokeResult(BaseModel):
    dimensions: list[str]
    written: list[UsageWriteSummary]
    quota: QuotaCheck
    rate_limit: RateLimitCheck


class ModelMockCallResponse(BaseModel):
    request: ModelRequest
    response: ModelResponse
    model_usage_id: str
    usage_hook: UsageSmokeResult
