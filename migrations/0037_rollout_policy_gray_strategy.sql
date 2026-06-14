CREATE TABLE IF NOT EXISTS ai_rollout_policy (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES sys_tenant(id) ON DELETE CASCADE,
    target_type TEXT NOT NULL,
    app_id UUID REFERENCES ai_app(id) ON DELETE CASCADE,
    app_release_id UUID REFERENCES ai_app_release(id) ON DELETE CASCADE,
    model_route_id UUID REFERENCES ai_model_route(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'draft',
    strategy TEXT NOT NULL DEFAULT 'canary',
    current_percentage NUMERIC(5, 2) NOT NULL DEFAULT 0,
    target_percentage NUMERIC(5, 2) NOT NULL DEFAULT 100,
    sticky_key TEXT NOT NULL DEFAULT 'user_id',
    cohort_rules JSONB NOT NULL DEFAULT '{}'::jsonb,
    guardrails JSONB NOT NULL DEFAULT '{}'::jsonb,
    metrics JSONB NOT NULL DEFAULT '{}'::jsonb,
    started_at TIMESTAMPTZ,
    paused_at TIMESTAMPTZ,
    completed_at TIMESTAMPTZ,
    created_by UUID,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (target_type IN ('app_release', 'model_route', 'template')),
    CHECK (status IN ('draft', 'active', 'paused', 'completed', 'rollback_required', 'rolled_back')),
    CHECK (strategy IN ('canary', 'percentage', 'cohort', 'tenant_allowlist')),
    CHECK (current_percentage >= 0 AND current_percentage <= 100),
    CHECK (target_percentage >= 0 AND target_percentage <= 100),
    CHECK (
        (target_type = 'app_release' AND app_release_id IS NOT NULL)
        OR (target_type = 'model_route' AND model_route_id IS NOT NULL)
        OR (target_type = 'template')
    )
);

CREATE INDEX IF NOT EXISTS idx_ai_rollout_policy_tenant_status
    ON ai_rollout_policy (tenant_id, status, updated_at DESC);

CREATE INDEX IF NOT EXISTS idx_ai_rollout_policy_app_release
    ON ai_rollout_policy (tenant_id, app_release_id)
    WHERE app_release_id IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_ai_rollout_policy_model_route
    ON ai_rollout_policy (tenant_id, model_route_id)
    WHERE model_route_id IS NOT NULL;

CREATE TABLE IF NOT EXISTS ai_rollout_stage (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES sys_tenant(id) ON DELETE CASCADE,
    rollout_policy_id UUID NOT NULL REFERENCES ai_rollout_policy(id) ON DELETE CASCADE,
    stage_order INTEGER NOT NULL,
    percentage NUMERIC(5, 2) NOT NULL,
    min_duration_seconds INTEGER NOT NULL DEFAULT 1800,
    auto_advance BOOLEAN NOT NULL DEFAULT false,
    approval_required BOOLEAN NOT NULL DEFAULT true,
    guardrails JSONB NOT NULL DEFAULT '{}'::jsonb,
    status TEXT NOT NULL DEFAULT 'pending',
    started_at TIMESTAMPTZ,
    completed_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (rollout_policy_id, stage_order),
    CHECK (stage_order > 0),
    CHECK (percentage >= 0 AND percentage <= 100),
    CHECK (status IN ('pending', 'active', 'passed', 'failed', 'skipped'))
);

CREATE INDEX IF NOT EXISTS idx_ai_rollout_stage_policy_order
    ON ai_rollout_stage (rollout_policy_id, stage_order);

CREATE TABLE IF NOT EXISTS ai_rollout_event (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES sys_tenant(id) ON DELETE CASCADE,
    rollout_policy_id UUID NOT NULL REFERENCES ai_rollout_policy(id) ON DELETE CASCADE,
    rollout_stage_id UUID REFERENCES ai_rollout_stage(id) ON DELETE SET NULL,
    event_type TEXT NOT NULL,
    from_percentage NUMERIC(5, 2),
    to_percentage NUMERIC(5, 2),
    reason TEXT,
    evidence JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_by UUID,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (event_type IN ('created', 'started', 'advanced', 'paused', 'resumed', 'guardrail_failed', 'rollback_requested', 'rolled_back', 'completed'))
);

CREATE INDEX IF NOT EXISTS idx_ai_rollout_event_policy_created
    ON ai_rollout_event (rollout_policy_id, created_at DESC);

INSERT INTO ai_rollout_policy (
    id,
    tenant_id,
    target_type,
    app_id,
    app_release_id,
    name,
    status,
    strategy,
    current_percentage,
    target_percentage,
    sticky_key,
    cohort_rules,
    guardrails,
    metrics,
    started_at,
    created_by
)
VALUES (
    '00000000-0000-0000-0000-000000037001',
    '00000000-0000-0000-0000-000000000101',
    'app_release',
    '00000000-0000-0000-0000-000000004001',
    '00000000-0000-0000-0000-000000014012',
    'Training App Release Canary',
    'active',
    'canary',
    25,
    100,
    'user_id',
    '{"include_roles": ["customer_admin", "training_manager"], "exclude_roles": []}'::jsonb,
    '{"max_error_rate": 0.02, "max_p95_ms": 2500, "min_eval_pass_rate": 0.95}'::jsonb,
    '{"source": "migration_0037_seed", "last_eval_pass_rate": 1.0}'::jsonb,
    now(),
    '00000000-0000-0000-0000-000000009001'
)
ON CONFLICT (id) DO UPDATE SET
    status = EXCLUDED.status,
    current_percentage = EXCLUDED.current_percentage,
    target_percentage = EXCLUDED.target_percentage,
    cohort_rules = EXCLUDED.cohort_rules,
    guardrails = EXCLUDED.guardrails,
    metrics = EXCLUDED.metrics,
    updated_at = now();

INSERT INTO ai_rollout_policy (
    id,
    tenant_id,
    target_type,
    app_id,
    model_route_id,
    name,
    status,
    strategy,
    current_percentage,
    target_percentage,
    sticky_key,
    cohort_rules,
    guardrails,
    metrics,
    started_at,
    created_by
)
VALUES (
    '00000000-0000-0000-0000-000000037002',
    '00000000-0000-0000-0000-000000000101',
    'model_route',
    '00000000-0000-0000-0000-000000004001',
    '00000000-0000-0000-0000-000000003001',
    'RAG Answer Model Route Canary',
    'active',
    'percentage',
    10,
    100,
    'conversation_id',
    '{"sample_rate": 0.10, "tenant_allowlist": ["demo"]}'::jsonb,
    '{"max_error_rate": 0.03, "max_cost_usd_per_day": 100, "breaker_must_be_closed": true}'::jsonb,
    '{"source": "migration_0037_seed"}'::jsonb,
    now(),
    '00000000-0000-0000-0000-000000009001'
)
ON CONFLICT (id) DO UPDATE SET
    status = EXCLUDED.status,
    current_percentage = EXCLUDED.current_percentage,
    target_percentage = EXCLUDED.target_percentage,
    cohort_rules = EXCLUDED.cohort_rules,
    guardrails = EXCLUDED.guardrails,
    metrics = EXCLUDED.metrics,
    updated_at = now();

INSERT INTO ai_rollout_stage (
    tenant_id,
    rollout_policy_id,
    stage_order,
    percentage,
    min_duration_seconds,
    auto_advance,
    approval_required,
    guardrails,
    status,
    started_at
)
SELECT
    policy.tenant_id,
    policy.id,
    stage.stage_order,
    stage.percentage,
    stage.min_duration_seconds,
    stage.auto_advance,
    stage.approval_required,
    stage.guardrails,
    CASE WHEN stage.percentage = policy.current_percentage THEN 'active' ELSE 'pending' END,
    CASE WHEN stage.percentage = policy.current_percentage THEN now() ELSE NULL END
FROM ai_rollout_policy policy
CROSS JOIN (
    VALUES
        (1, 1::numeric, 1800, false, true, '{"max_error_rate": 0.01}'::jsonb),
        (2, 5::numeric, 3600, false, true, '{"max_error_rate": 0.02}'::jsonb),
        (3, 10::numeric, 7200, false, true, '{"max_error_rate": 0.02}'::jsonb),
        (4, 25::numeric, 14400, false, true, '{"max_error_rate": 0.03}'::jsonb),
        (5, 50::numeric, 28800, false, true, '{"max_error_rate": 0.03}'::jsonb),
        (6, 100::numeric, 604800, false, true, '{"max_error_rate": 0.03, "requires_soak": true}'::jsonb)
) AS stage(stage_order, percentage, min_duration_seconds, auto_advance, approval_required, guardrails)
WHERE policy.id IN (
    '00000000-0000-0000-0000-000000037001',
    '00000000-0000-0000-0000-000000037002'
)
ON CONFLICT (rollout_policy_id, stage_order) DO UPDATE SET
    percentage = EXCLUDED.percentage,
    min_duration_seconds = EXCLUDED.min_duration_seconds,
    auto_advance = EXCLUDED.auto_advance,
    approval_required = EXCLUDED.approval_required,
    guardrails = EXCLUDED.guardrails,
    status = EXCLUDED.status,
    started_at = EXCLUDED.started_at,
    updated_at = now();

INSERT INTO ai_rollout_event (
    tenant_id,
    rollout_policy_id,
    event_type,
    from_percentage,
    to_percentage,
    reason,
    evidence,
    created_by
)
SELECT
    policy.tenant_id,
    policy.id,
    'started',
    0,
    policy.current_percentage,
    'seeded rollout policy for production runtime convergence',
    jsonb_build_object('source', 'migration_0037_seed', 'strategy', policy.strategy),
    policy.created_by
FROM ai_rollout_policy policy
WHERE policy.id IN (
    '00000000-0000-0000-0000-000000037001',
    '00000000-0000-0000-0000-000000037002'
)
  AND NOT EXISTS (
      SELECT 1
      FROM ai_rollout_event event
      WHERE event.rollout_policy_id = policy.id
        AND event.event_type = 'started'
  );

INSERT INTO ai_observability_rule (tenant_id, metric_name, severity, threshold, runbook_url)
VALUES
    (
        '00000000-0000-0000-0000-000000000101',
        'rollout_guardrail_failure',
        'critical',
        '{"max_failures": 0}'::jsonb,
        'docs/PRODUCTION_HARDENING.md#rollout-and-gray-strategy'
    ),
    (
        '00000000-0000-0000-0000-000000000101',
        'rollout_paused_age',
        'warning',
        '{"max_paused_seconds": 86400}'::jsonb,
        'docs/PRODUCTION_HARDENING.md#rollout-and-gray-strategy'
    )
ON CONFLICT (tenant_id, metric_name, severity) DO UPDATE SET
    threshold = EXCLUDED.threshold,
    runbook_url = EXCLUDED.runbook_url,
    enabled = true,
    updated_at = now();
