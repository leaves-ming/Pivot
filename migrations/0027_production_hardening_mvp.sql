ALTER TABLE ai_model_deployment
    ADD COLUMN IF NOT EXISTS endpoint_zone TEXT,
    ADD COLUMN IF NOT EXISTS egress_allowed BOOLEAN NOT NULL DEFAULT false;

UPDATE ai_model_deployment
SET endpoint_zone = COALESCE(endpoint_zone, network_zone)
WHERE endpoint_zone IS NULL;

CREATE TABLE IF NOT EXISTS ai_security_policy (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID REFERENCES sys_tenant(id) ON DELETE CASCADE,
    policy_type TEXT NOT NULL,
    name TEXT NOT NULL,
    enabled BOOLEAN NOT NULL DEFAULT true,
    config JSONB NOT NULL DEFAULT '{}'::jsonb,
    enforced_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (tenant_id, policy_type)
);

CREATE INDEX IF NOT EXISTS idx_ai_security_policy_lookup
    ON ai_security_policy (tenant_id, policy_type, enabled);

CREATE TABLE IF NOT EXISTS ai_observability_rule (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID REFERENCES sys_tenant(id) ON DELETE CASCADE,
    metric_name TEXT NOT NULL,
    severity TEXT NOT NULL,
    threshold JSONB NOT NULL DEFAULT '{}'::jsonb,
    window_seconds INTEGER NOT NULL DEFAULT 300,
    enabled BOOLEAN NOT NULL DEFAULT true,
    runbook_url TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (tenant_id, metric_name, severity)
);

CREATE TABLE IF NOT EXISTS ai_backup_policy (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID REFERENCES sys_tenant(id) ON DELETE CASCADE,
    target TEXT NOT NULL,
    schedule_cron TEXT NOT NULL,
    retention_days INTEGER NOT NULL,
    storage_uri TEXT NOT NULL,
    encryption_required BOOLEAN NOT NULL DEFAULT true,
    last_backup_at TIMESTAMPTZ,
    status TEXT NOT NULL DEFAULT 'configured',
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (tenant_id, target)
);

CREATE TABLE IF NOT EXISTS ai_restore_drill (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID REFERENCES sys_tenant(id) ON DELETE CASCADE,
    backup_policy_id UUID REFERENCES ai_backup_policy(id) ON DELETE SET NULL,
    target TEXT NOT NULL,
    status TEXT NOT NULL,
    started_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    finished_at TIMESTAMPTZ,
    report JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_by UUID
);

CREATE INDEX IF NOT EXISTS idx_ai_restore_drill_tenant_started
    ON ai_restore_drill (tenant_id, started_at DESC);

CREATE TABLE IF NOT EXISTS ai_data_retention_policy (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID REFERENCES sys_tenant(id) ON DELETE CASCADE,
    resource_type TEXT NOT NULL,
    retention_days INTEGER NOT NULL,
    delete_mode TEXT NOT NULL DEFAULT 'soft_delete',
    export_supported BOOLEAN NOT NULL DEFAULT true,
    legal_hold_supported BOOLEAN NOT NULL DEFAULT false,
    enabled BOOLEAN NOT NULL DEFAULT true,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (tenant_id, resource_type)
);

CREATE TABLE IF NOT EXISTS ai_deployment_profile (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    code TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    profile_type TEXT NOT NULL,
    config JSONB NOT NULL DEFAULT '{}'::jsonb,
    documentation_url TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS ai_performance_baseline (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID REFERENCES sys_tenant(id) ON DELETE CASCADE,
    scenario TEXT NOT NULL,
    target_p95_ms INTEGER NOT NULL,
    target_error_rate NUMERIC(8, 6) NOT NULL DEFAULT 0.01,
    target_throughput_per_minute INTEGER,
    last_measured JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (tenant_id, scenario)
);

CREATE INDEX IF NOT EXISTS idx_ai_public_link_active_expiry
    ON ai_public_link (tenant_id, expires_at)
    WHERE revoked_at IS NULL;

CREATE INDEX IF NOT EXISTS idx_ai_api_key_active_scope
    ON ai_api_key (tenant_id, expires_at)
    WHERE revoked_at IS NULL;

CREATE INDEX IF NOT EXISTS idx_ai_model_usage_tenant_task_time
    ON ai_model_usage (tenant_id, task, occurred_at DESC);

CREATE INDEX IF NOT EXISTS idx_ai_run_event_type_time
    ON ai_run_event (event_type, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_ai_chunk_tenant_dataset_created
    ON ai_chunk (tenant_id, dataset_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_training_progress_tenant_activity
    ON training_learning_progress (tenant_id, last_activity_at DESC);

INSERT INTO ai_security_policy (tenant_id, policy_type, name, config, enforced_at)
VALUES
    (
        '00000000-0000-0000-0000-000000000101',
        'secret_manager',
        'Secret Manager Boundary',
        '{"providers": ["local_aes_gcm", "vault", "kms"], "required_env": "PIVOT_SECRET_MANAGER", "default_provider": "local_aes_gcm"}'::jsonb,
        now()
    ),
    (
        '00000000-0000-0000-0000-000000000101',
        'secret_rotation',
        'Secret Rotation',
        '{"max_age_days": 90, "audit_action": "sys.secret.rotate"}'::jsonb,
        now()
    ),
    (
        '00000000-0000-0000-0000-000000000101',
        'api_key_scope',
        'API Key Scope Enforcement',
        '{"require_scopes": true, "require_expiry": true, "max_ttl_days": 180}'::jsonb,
        now()
    ),
    (
        '00000000-0000-0000-0000-000000000101',
        'public_link_ttl',
        'Public Link TTL',
        '{"max_ttl_seconds": 86400, "require_expiry": true}'::jsonb,
        now()
    ),
    (
        '00000000-0000-0000-0000-000000000101',
        'external_request_allow_list',
        'External Request Allow List',
        '{"mode": "deny_by_default", "allowed_hosts": ["api.github.com", "open.feishu.cn"]}'::jsonb,
        now()
    ),
    (
        '00000000-0000-0000-0000-000000000101',
        'model_endpoint_network_zone',
        'Model Endpoint Network Zone',
        '{"allowed_zones": ["private", "dedicated", "public-approved"], "public_fallback_requires": "explicit_approval"}'::jsonb,
        now()
    ),
    (
        '00000000-0000-0000-0000-000000000101',
        'webhook_replay_protection',
        'Webhook Replay Protection',
        '{"signature_required": true, "idempotency_window_seconds": 300, "timestamp_skew_seconds": 300}'::jsonb,
        now()
    ),
    (
        '00000000-0000-0000-0000-000000000101',
        'parser_sandbox',
        'Parser Sandbox',
        '{"enabled": true, "network": "disabled", "max_file_bytes": 26214400, "timeout_seconds": 120}'::jsonb,
        now()
    ),
    (
        '00000000-0000-0000-0000-000000000101',
        'high_risk_tool_approval',
        'High Risk Tool Approval',
        '{"default": "manual", "deny_without_approval": true}'::jsonb,
        now()
    ),
    (
        '00000000-0000-0000-0000-000000000101',
        'audit_immutability',
        'Audit Immutability Policy',
        '{"mode": "append_only", "delete_requires_export_and_legal_hold_clearance": true}'::jsonb,
        now()
    )
ON CONFLICT (tenant_id, policy_type) DO UPDATE SET
    name = EXCLUDED.name,
    enabled = true,
    config = EXCLUDED.config,
    enforced_at = EXCLUDED.enforced_at,
    updated_at = now();

INSERT INTO ai_observability_rule (tenant_id, metric_name, severity, threshold, runbook_url)
VALUES
    ('00000000-0000-0000-0000-000000000101', 'http_error_rate', 'critical', '{"max_rate": 0.05}'::jsonb, 'docs/PRODUCTION_HARDENING.md#error-alert'),
    ('00000000-0000-0000-0000-000000000101', 'rag_answer_p95_ms', 'warning', '{"max_ms": 6000}'::jsonb, 'docs/PRODUCTION_HARDENING.md#latency-alert'),
    ('00000000-0000-0000-0000-000000000101', 'model_cost_daily', 'warning', '{"max_usd": 100}'::jsonb, 'docs/PRODUCTION_HARDENING.md#cost-alert'),
    ('00000000-0000-0000-0000-000000000101', 'model_provider_health', 'critical', '{"max_failed_health_checks": 3}'::jsonb, 'docs/PRODUCTION_HARDENING.md#model-provider-health-alert'),
    ('00000000-0000-0000-0000-000000000101', 'parser_queue_backlog', 'warning', '{"max_queued": 100, "max_oldest_seconds": 600}'::jsonb, 'docs/PRODUCTION_HARDENING.md#parser-backlog-alert'),
    ('00000000-0000-0000-0000-000000000101', 'milvus_health', 'critical', '{"max_unhealthy_seconds": 60}'::jsonb, 'docs/PRODUCTION_HARDENING.md#milvus-health-alert'),
    ('00000000-0000-0000-0000-000000000101', 'postgres_backup_age', 'critical', '{"max_age_hours": 24}'::jsonb, 'docs/PRODUCTION_HARDENING.md#backup-alert')
ON CONFLICT (tenant_id, metric_name, severity) DO UPDATE SET
    threshold = EXCLUDED.threshold,
    runbook_url = EXCLUDED.runbook_url,
    enabled = true,
    updated_at = now();

INSERT INTO ai_backup_policy (tenant_id, target, schedule_cron, retention_days, storage_uri, metadata)
VALUES
    (
        '00000000-0000-0000-0000-000000000101',
        'postgres',
        '0 2 * * *',
        14,
        's3://pivot-backups/postgres',
        '{"tool": "pg_dump", "restore_drill_frequency_days": 30}'::jsonb
    ),
    (
        '00000000-0000-0000-0000-000000000101',
        'object_storage',
        '30 2 * * *',
        14,
        's3://pivot-backups/assets',
        '{"tool": "mc mirror", "restore_drill_frequency_days": 30}'::jsonb
    )
ON CONFLICT (tenant_id, target) DO UPDATE SET
    schedule_cron = EXCLUDED.schedule_cron,
    retention_days = EXCLUDED.retention_days,
    storage_uri = EXCLUDED.storage_uri,
    metadata = EXCLUDED.metadata,
    updated_at = now();

INSERT INTO ai_restore_drill (tenant_id, backup_policy_id, target, status, finished_at, report)
SELECT
    policy.tenant_id,
    policy.id,
    policy.target,
    'planned',
    NULL,
    '{"next_step": "run scripts/backup_restore_drill.py against staging backup"}'::jsonb
FROM ai_backup_policy policy
WHERE policy.tenant_id = '00000000-0000-0000-0000-000000000101'
  AND NOT EXISTS (
      SELECT 1
      FROM ai_restore_drill drill
      WHERE drill.tenant_id = policy.tenant_id
        AND drill.backup_policy_id = policy.id
  );

INSERT INTO ai_data_retention_policy (tenant_id, resource_type, retention_days, delete_mode, export_supported, legal_hold_supported)
VALUES
    ('00000000-0000-0000-0000-000000000101', 'ai_run_event', 180, 'archive_then_delete', true, true),
    ('00000000-0000-0000-0000-000000000101', 'ai_eval_run', 365, 'archive_then_delete', true, false),
    ('00000000-0000-0000-0000-000000000101', 'ai_rag_run', 365, 'soft_delete', true, true),
    ('00000000-0000-0000-0000-000000000101', 'training_learning_record', 730, 'soft_delete', true, true),
    ('00000000-0000-0000-0000-000000000101', 'uploaded_asset', 730, 'hard_delete_after_export', true, true),
    ('00000000-0000-0000-0000-000000000101', 'sys_audit_log', 1095, 'append_only_archive', true, true)
ON CONFLICT (tenant_id, resource_type) DO UPDATE SET
    retention_days = EXCLUDED.retention_days,
    delete_mode = EXCLUDED.delete_mode,
    export_supported = EXCLUDED.export_supported,
    legal_hold_supported = EXCLUDED.legal_hold_supported,
    enabled = true,
    updated_at = now();

INSERT INTO ai_deployment_profile (code, name, profile_type, config, documentation_url)
VALUES
    ('shared-saas', 'Shared SaaS', 'shared', '{"tenant_isolation": "logical", "model_endpoint": "platform", "object_storage": "shared_bucket_prefix"}'::jsonb, 'docs/DEPLOYMENT.md#shared-saas'),
    ('dedicated-tenant', 'Dedicated Tenant', 'dedicated', '{"tenant_isolation": "dedicated_database_or_schema", "model_endpoint": "tenant_route", "object_storage": "dedicated_bucket"}'::jsonb, 'docs/DEPLOYMENT.md#dedicated-tenant'),
    ('private-deployment', 'Private Deployment', 'private', '{"tenant_isolation": "single_customer", "model_endpoint": "private_network", "object_storage": "customer_controlled"}'::jsonb, 'docs/DEPLOYMENT.md#private-deployment')
ON CONFLICT (code) DO UPDATE SET
    name = EXCLUDED.name,
    profile_type = EXCLUDED.profile_type,
    config = EXCLUDED.config,
    documentation_url = EXCLUDED.documentation_url,
    updated_at = now();

INSERT INTO ai_performance_baseline (tenant_id, scenario, target_p95_ms, target_error_rate, target_throughput_per_minute)
VALUES
    ('00000000-0000-0000-0000-000000000101', 'rag_answer', 6000, 0.01, 60),
    ('00000000-0000-0000-0000-000000000101', 'file_upload_25mb', 15000, 0.01, 20),
    ('00000000-0000-0000-0000-000000000101', 'parser_worker_parse_pdf', 120000, 0.03, 10),
    ('00000000-0000-0000-0000-000000000101', 'embedding_job_batch_100', 180000, 0.02, 5),
    ('00000000-0000-0000-0000-000000000101', 'milvus_search_top_k_10', 1200, 0.01, 300),
    ('00000000-0000-0000-0000-000000000101', 'run_event_write', 200, 0.005, 3000),
    ('00000000-0000-0000-0000-000000000101', 'trace_query', 800, 0.005, 600),
    ('00000000-0000-0000-0000-000000000101', 'admin_frontend_first_screen', 2500, 0.01, NULL)
ON CONFLICT (tenant_id, scenario) DO UPDATE SET
    target_p95_ms = EXCLUDED.target_p95_ms,
    target_error_rate = EXCLUDED.target_error_rate,
    target_throughput_per_minute = EXCLUDED.target_throughput_per_minute,
    updated_at = now();
