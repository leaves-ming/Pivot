ALTER TABLE ai_eval_case
    ADD COLUMN IF NOT EXISTS review_status TEXT NOT NULL DEFAULT 'pending',
    ADD COLUMN IF NOT EXISTS reviewed_by UUID,
    ADD COLUMN IF NOT EXISTS reviewed_at TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS review_note TEXT;

CREATE INDEX IF NOT EXISTS idx_ai_eval_case_review_status
    ON ai_eval_case (eval_dataset_id, review_status, created_at DESC);

CREATE TABLE IF NOT EXISTS ai_production_soak_run (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID REFERENCES sys_tenant(id) ON DELETE CASCADE,
    started_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    finished_at TIMESTAMPTZ,
    required_duration_seconds INTEGER NOT NULL DEFAULT 604800,
    observed_duration_seconds INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'running',
    checks JSONB NOT NULL DEFAULT '[]'::jsonb,
    report JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_by UUID,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_ai_production_soak_tenant_started
    ON ai_production_soak_run (tenant_id, started_at DESC);

INSERT INTO ai_security_policy (tenant_id, policy_type, name, config, enforced_at)
VALUES
    (
        '00000000-0000-0000-0000-000000000101',
        'private_model_no_fallback',
        'Private Model No Out-of-Bounds Fallback',
        '{"private_model_required_env": "PIVOT_PRIVATE_MODEL_REQUIRED", "fallback_requires": "tenant_explicit_approval"}'::jsonb,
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
    ('00000000-0000-0000-0000-000000000101', 'run_event_write_p95_ms', 'warning', '{"max_ms": 200}'::jsonb, 'docs/PRODUCTION_HARDENING.md#run-event-write'),
    ('00000000-0000-0000-0000-000000000101', 'frontend_first_screen_ms', 'warning', '{"max_ms": 2500}'::jsonb, 'docs/PRODUCTION_HARDENING.md#frontend-first-screen'),
    ('00000000-0000-0000-0000-000000000101', 'tenant_query_p95_ms', 'warning', '{"max_ms": 1000}'::jsonb, 'docs/PRODUCTION_HARDENING.md#tenant-query')
ON CONFLICT (tenant_id, metric_name, severity) DO UPDATE SET
    threshold = EXCLUDED.threshold,
    runbook_url = EXCLUDED.runbook_url,
    enabled = true,
    updated_at = now();

INSERT INTO ai_deployment_profile (code, name, profile_type, config, documentation_url)
VALUES
    (
        'rabbitmq-queue',
        'RabbitMQ Queue Backend',
        'queue',
        '{"queue_backend": "rabbitmq", "env": ["PIVOT_QUEUE_BACKEND=rabbitmq", "PIVOT_RABBITMQ_URL"], "fallback": "postgres"}'::jsonb,
        'docs/DEPLOYMENT.md#rabbitmq-optional-queue'
    )
ON CONFLICT (code) DO UPDATE SET
    name = EXCLUDED.name,
    profile_type = EXCLUDED.profile_type,
    config = EXCLUDED.config,
    documentation_url = EXCLUDED.documentation_url,
    updated_at = now();
