export type ProductionReadinessReport = {
  status: string;
  environment: string;
  checks: ProductionCheck[];
  security_policies: PolicySummary[];
  observability_rules: ObservabilityRuleSummary[];
  backup_policies: BackupPolicySummary[];
  restore_drills: RestoreDrillSummary[];
  soak_runs: SoakRunSummary[];
  model_circuit_breakers: ModelCircuitBreakerSummary[];
  model_ops_alerts: ModelOpsAlertSummary[];
  alert_deliveries: AlertDeliverySummary[];
  rollout_policies: RolloutPolicySummary[];
  retention_policies: RetentionPolicySummary[];
  deployment_profiles: DeploymentProfileSummary[];
  performance_baselines: PerformanceBaselineSummary[];
};

export type ProductionCheck = {
  name: string;
  status: string;
  severity: string;
  detail: string;
};

export type PolicySummary = {
  policy_type: string;
  name: string;
  enabled: boolean;
  config: Record<string, unknown>;
};

export type ObservabilityRuleSummary = {
  metric_name: string;
  severity: string;
  threshold: Record<string, unknown>;
  window_seconds: number;
  enabled: boolean;
  runbook_url: string | null;
};

export type BackupPolicySummary = {
  target: string;
  schedule_cron: string;
  retention_days: number;
  storage_uri: string;
  encryption_required: boolean;
  last_backup_at: string | null;
  status: string;
};

export type RestoreDrillSummary = {
  target: string;
  status: string;
  started_at: string;
  finished_at: string | null;
  report: Record<string, unknown>;
};

export type SoakRunSummary = {
  status: string;
  started_at: string;
  finished_at: string | null;
  required_duration_seconds: number;
  observed_duration_seconds: number;
  report: Record<string, unknown>;
};

export type ModelCircuitBreakerSummary = {
  route_id: string;
  task: string;
  model_kind: string;
  model_profile: string;
  state: string;
  failure_count: number;
  success_count: number;
  error_rate: string;
  opened_at: string | null;
  half_opened_at: string | null;
  next_probe_at: string | null;
  last_failure_at: string | null;
  last_success_at: string | null;
  reason: string | null;
  config: Record<string, unknown>;
  metrics: Record<string, unknown>;
  updated_at: string;
};

export type ModelOpsAlertSummary = {
  id: string;
  alert_type: string;
  severity: string;
  status: string;
  title: string;
  summary: string;
  route_id: string | null;
  task: string | null;
  model_kind: string | null;
  model_profile: string | null;
  signal: Record<string, unknown>;
  delivery_policy: Record<string, unknown>;
  first_triggered_at: string;
  last_triggered_at: string;
  acknowledged_at: string | null;
  resolved_at: string | null;
  updated_at: string;
};

export type AlertDeliverySummary = {
  id: string;
  alert_id: string;
  alert_type: string;
  channel: string;
  target: string | null;
  status: string;
  attempt_count: number;
  next_retry_at: string | null;
  last_attempt_at: string | null;
  sent_at: string | null;
  error_message: string | null;
  created_at: string;
};

export type RolloutPolicySummary = {
  id: string;
  target_type: string;
  target_name: string;
  status: string;
  strategy: string;
  current_percentage: string;
  target_percentage: string;
  sticky_key: string;
  cohort_rules: Record<string, unknown>;
  guardrails: Record<string, unknown>;
  metrics: Record<string, unknown>;
  stage_count: number;
  event_count: number;
  started_at: string | null;
  paused_at: string | null;
  completed_at: string | null;
  updated_at: string;
};

export type RetentionPolicySummary = {
  resource_type: string;
  retention_days: number;
  delete_mode: string;
  export_supported: boolean;
  legal_hold_supported: boolean;
  enabled: boolean;
};

export type DeploymentProfileSummary = {
  code: string;
  name: string;
  profile_type: string;
  config: Record<string, unknown>;
  documentation_url: string | null;
};

export type PerformanceBaselineSummary = {
  scenario: string;
  target_p95_ms: number;
  target_error_rate: string;
  target_throughput_per_minute: number | null;
  last_measured: Record<string, unknown>;
};

export type ProductionConfigExport = {
  env: string;
  http_addr: string;
  metrics_enabled: boolean;
  otel_configured: boolean;
  secret_manager: string;
  external_allow_list: string[];
  public_link_default_ttl_seconds: number;
  object_store_backend: string;
  queue_backend: string;
  rabbitmq_configured: boolean;
  queue_runtime: {
    backend: string;
    batch_size: number;
    postgres_agent_worker_supported: boolean;
    rabbitmq_selected: boolean;
    rabbitmq_configured: boolean;
    rabbitmq_adapter_status: string;
  };
  queue_batch_size: number;
  agent_worker_enabled: boolean;
  agent_worker_runtime: {
    enabled: boolean;
    queue: string;
    backend: string;
    batch_size: number;
    lease_timeout_seconds: number;
    status: string;
  };
  eval_worker_enabled: boolean;
  parser_worker_enabled: boolean;
  parser_max_workers: number;
  provider_lease_timeout_seconds: number;
  parser_sandbox_enabled: boolean;
  parser_sandbox_network: string;
  backup_dir: string;
  private_model_required: boolean;
  readiness_status: string;
  security_policies: PolicySummary[];
  observability_rules: ObservabilityRuleSummary[];
  backup_policies: BackupPolicySummary[];
  model_circuit_breakers: ModelCircuitBreakerSummary[];
  model_ops_alerts: ModelOpsAlertSummary[];
  alert_deliveries: AlertDeliverySummary[];
  rollout_policies: RolloutPolicySummary[];
  retention_policies: RetentionPolicySummary[];
  deployment_profiles: DeploymentProfileSummary[];
};
