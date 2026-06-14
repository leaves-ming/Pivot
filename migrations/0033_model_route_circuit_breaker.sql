CREATE TABLE IF NOT EXISTS ai_model_route_circuit_breaker (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES sys_tenant(id) ON DELETE CASCADE,
    model_route_id UUID NOT NULL REFERENCES ai_model_route(id) ON DELETE CASCADE,
    state TEXT NOT NULL DEFAULT 'closed',
    failure_count INTEGER NOT NULL DEFAULT 0,
    success_count INTEGER NOT NULL DEFAULT 0,
    error_rate NUMERIC(8, 6) NOT NULL DEFAULT 0,
    opened_at TIMESTAMPTZ,
    half_opened_at TIMESTAMPTZ,
    next_probe_at TIMESTAMPTZ,
    last_failure_at TIMESTAMPTZ,
    last_success_at TIMESTAMPTZ,
    reason TEXT,
    config JSONB NOT NULL DEFAULT '{
        "failure_threshold": 5,
        "success_threshold": 2,
        "error_rate_threshold": 0.5,
        "window_seconds": 300,
        "open_seconds": 60
    }'::jsonb,
    metrics JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (tenant_id, model_route_id),
    CHECK (state IN ('closed', 'open', 'half_open')),
    CHECK (failure_count >= 0),
    CHECK (success_count >= 0),
    CHECK (error_rate >= 0 AND error_rate <= 1)
);

CREATE INDEX IF NOT EXISTS idx_ai_model_route_circuit_breaker_state
    ON ai_model_route_circuit_breaker (tenant_id, state, updated_at DESC);

CREATE INDEX IF NOT EXISTS idx_ai_model_route_circuit_breaker_probe
    ON ai_model_route_circuit_breaker (tenant_id, next_probe_at)
    WHERE state IN ('open', 'half_open');

INSERT INTO ai_model_route_circuit_breaker (tenant_id, model_route_id, state, config, metrics)
SELECT
    route.tenant_id,
    route.id,
    'closed',
    '{
        "failure_threshold": 5,
        "success_threshold": 2,
        "error_rate_threshold": 0.5,
        "window_seconds": 300,
        "open_seconds": 60
    }'::jsonb,
    jsonb_build_object('source', 'migration_0033_seed')
FROM ai_model_route route
WHERE route.tenant_id IS NOT NULL
ON CONFLICT (tenant_id, model_route_id) DO NOTHING;

INSERT INTO ai_observability_rule (tenant_id, metric_name, severity, threshold, runbook_url)
VALUES
    (
        '00000000-0000-0000-0000-000000000101',
        'model_route_circuit_breaker_open',
        'warning',
        '{"max_open": 0, "max_half_open_seconds": 300}'::jsonb,
        'docs/PRODUCTION_HARDENING.md#model-route-circuit-breaker'
    )
ON CONFLICT (tenant_id, metric_name, severity) DO UPDATE SET
    threshold = EXCLUDED.threshold,
    runbook_url = EXCLUDED.runbook_url,
    enabled = true,
    updated_at = now();
