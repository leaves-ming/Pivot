CREATE TABLE IF NOT EXISTS ai_model_ops_alert (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES sys_tenant(id) ON DELETE CASCADE,
    observability_rule_id UUID REFERENCES ai_observability_rule(id) ON DELETE SET NULL,
    model_route_id UUID REFERENCES ai_model_route(id) ON DELETE SET NULL,
    model_profile_id UUID REFERENCES ai_model_profile(id) ON DELETE SET NULL,
    alert_type TEXT NOT NULL,
    severity TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'open',
    title TEXT NOT NULL,
    summary TEXT NOT NULL DEFAULT '',
    signal JSONB NOT NULL DEFAULT '{}'::jsonb,
    delivery_policy JSONB NOT NULL DEFAULT '{"channels": ["admin_console"], "retry_seconds": 300}'::jsonb,
    first_triggered_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_triggered_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    acknowledged_by UUID,
    acknowledged_at TIMESTAMPTZ,
    resolved_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (severity IN ('info', 'warning', 'critical')),
    CHECK (status IN ('open', 'acknowledged', 'resolved', 'suppressed'))
);

CREATE INDEX IF NOT EXISTS idx_ai_model_ops_alert_tenant_status
    ON ai_model_ops_alert (tenant_id, status, severity, last_triggered_at DESC);

CREATE INDEX IF NOT EXISTS idx_ai_model_ops_alert_route_status
    ON ai_model_ops_alert (tenant_id, model_route_id, status, last_triggered_at DESC);

CREATE INDEX IF NOT EXISTS idx_ai_model_ops_alert_rule_status
    ON ai_model_ops_alert (tenant_id, observability_rule_id, status, last_triggered_at DESC);

CREATE TABLE IF NOT EXISTS ai_alert_delivery (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES sys_tenant(id) ON DELETE CASCADE,
    alert_id UUID NOT NULL REFERENCES ai_model_ops_alert(id) ON DELETE CASCADE,
    channel TEXT NOT NULL,
    target TEXT,
    status TEXT NOT NULL DEFAULT 'pending',
    attempt_count INTEGER NOT NULL DEFAULT 0,
    next_retry_at TIMESTAMPTZ,
    last_attempt_at TIMESTAMPTZ,
    sent_at TIMESTAMPTZ,
    provider_message_id TEXT,
    error_message TEXT,
    payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (status IN ('pending', 'sent', 'failed', 'skipped')),
    CHECK (attempt_count >= 0)
);

CREATE INDEX IF NOT EXISTS idx_ai_alert_delivery_tenant_status
    ON ai_alert_delivery (tenant_id, status, next_retry_at, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_ai_alert_delivery_alert
    ON ai_alert_delivery (alert_id, created_at DESC);

INSERT INTO ai_observability_rule (tenant_id, metric_name, severity, threshold, runbook_url)
VALUES
    (
        '00000000-0000-0000-0000-000000000101',
        'model_route_error_rate',
        'critical',
        '{"max_rate": 0.1, "window_seconds": 300}'::jsonb,
        'docs/PRODUCTION_HARDENING.md#model-ops-alerts'
    ),
    (
        '00000000-0000-0000-0000-000000000101',
        'model_route_latency_p95_ms',
        'warning',
        '{"max_ms": 8000, "window_seconds": 300}'::jsonb,
        'docs/PRODUCTION_HARDENING.md#model-ops-alerts'
    ),
    (
        '00000000-0000-0000-0000-000000000101',
        'alert_delivery_failure',
        'warning',
        '{"max_failed": 0, "max_pending_seconds": 600}'::jsonb,
        'docs/PRODUCTION_HARDENING.md#model-ops-alerts'
    )
ON CONFLICT (tenant_id, metric_name, severity) DO UPDATE SET
    threshold = EXCLUDED.threshold,
    runbook_url = EXCLUDED.runbook_url,
    enabled = true,
    updated_at = now();
