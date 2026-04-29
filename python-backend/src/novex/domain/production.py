from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel


class ProductionCheck(BaseModel):
    name: str
    status: str
    severity: str
    detail: str


class ProductionReadinessReport(BaseModel):
    status: str
    environment: str
    checks: List[ProductionCheck]
    security_policies: List[Dict[str, Any]]
    observability_rules: List[Dict[str, Any]]
    backup_policies: List[Dict[str, Any]]
    restore_drills: List[Dict[str, Any]]
    soak_runs: List[Dict[str, Any]]
    model_circuit_breakers: List[Dict[str, Any]]
    model_ops_alerts: List[Dict[str, Any]]
    alert_deliveries: List[Dict[str, Any]]
    rollout_policies: List[Dict[str, Any]]
    retention_policies: List[Dict[str, Any]]
    deployment_profiles: List[Dict[str, Any]]
    performance_baselines: List[Dict[str, Any]]


class ProductionMetricsSnapshot(BaseModel):
    run_count: int
    failed_runs: int
    tool_calls: int
    eval_runs: int
    queued_jobs: int
    parser_jobs: int
    model_usage: int
    active_model_routes: int
    open_model_breakers: int
    open_model_alerts: int
    critical_model_alerts: int
    failed_alert_deliveries: int
    active_rollouts: int
    paused_rollouts: int
    run_error_rate: float
    model_cost_daily: float


class ProductionPolicyViolationCounts(BaseModel):
    public_links_without_expiry: int
    api_keys_without_scope: int
    high_risk_without_manual_approval: int
    public_model_without_approval: int
    private_route_with_public_fallback: int
    webhooks_without_secret: int


class ProductionReadinessCounters(BaseModel):
    active_model_routes: int
    model_circuit_breaker_count: int
    open_model_circuit_breakers: int
    open_critical_model_ops_alerts: int
    failed_alert_deliveries: int
    overdue_alert_deliveries: int
    paused_rollouts: int
    rollback_required_rollouts: int


class PerformanceMetricRow(BaseModel):
    scenario: str
    target_p95_ms: int
    last_p95_ms: Optional[float] = None


class QueueRuntimeStatus(BaseModel):
    backend: str
    batch_size: int
    postgres_agent_worker_supported: bool
    rabbitmq_selected: bool
    rabbitmq_configured: bool
    rabbitmq_adapter_status: str


class AgentWorkerRuntimeStatus(BaseModel):
    enabled: bool
    queue: str
    backend: str
    batch_size: int
    lease_timeout_seconds: int
    status: str


class ProductionConfigExport(BaseModel):
    env: str
    http_addr: str
    metrics_enabled: bool
    otel_configured: bool
    secret_manager: str
    external_allow_list: List[str]
    public_link_default_ttl_seconds: int
    object_store_backend: str
    queue_backend: str
    rabbitmq_configured: bool
    queue_runtime: QueueRuntimeStatus
    queue_batch_size: int
    agent_worker_enabled: bool
    agent_worker_runtime: AgentWorkerRuntimeStatus
    eval_worker_enabled: bool
    parser_worker_enabled: bool
    parser_max_workers: int
    provider_lease_timeout_seconds: int
    parser_sandbox_enabled: bool
    parser_sandbox_network: str
    backup_dir: str
    private_model_required: bool
    readiness_status: str
    security_policies: List[Dict[str, Any]]
    observability_rules: List[Dict[str, Any]]
    backup_policies: List[Dict[str, Any]]
    model_circuit_breakers: List[Dict[str, Any]]
    model_ops_alerts: List[Dict[str, Any]]
    alert_deliveries: List[Dict[str, Any]]
    rollout_policies: List[Dict[str, Any]]
    retention_policies: List[Dict[str, Any]]
    deployment_profiles: List[Dict[str, Any]]


class ReadinessComponent(BaseModel):
    name: str
    status: str
    detail: str
    optional: bool = False
    metadata: Optional[Dict[str, object]] = None


class SystemReadiness(BaseModel):
    status: str
    service: str
    version: str
    environment: str
    components: List[ReadinessComponent]
    database: str
    worker: str
    provider: str
    rabbitmq: str
    otel: str
    metrics_enabled: bool


class HealthResponse(BaseModel):
    status: str
    service: str
    version: str
    env: str
    database: str


class VersionResponse(BaseModel):
    service: str
    version: str
    foundation_modules: List[str]


class FoundationModule(BaseModel):
    name: str
    status: str


class RequestContextResponse(BaseModel):
    tenant_id: str
    user_id: str
    role_codes: List[str]
    tenant_header: str
    user_header: str


class DatabaseReadiness(BaseModel):
    status: str
    detail: str
    latency_ms: Optional[float] = None
