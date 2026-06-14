CREATE TABLE IF NOT EXISTS ai_trace_bundle (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES sys_tenant(id) ON DELETE CASCADE,
    run_id UUID NOT NULL REFERENCES ai_run(id) ON DELETE CASCADE,
    trace_id TEXT NOT NULL,
    bundle_type TEXT NOT NULL DEFAULT 'run_graph',
    status TEXT NOT NULL DEFAULT 'captured',
    summary JSONB NOT NULL DEFAULT '{}'::jsonb,
    graph JSONB NOT NULL DEFAULT '{}'::jsonb,
    retention_policy JSONB NOT NULL DEFAULT '{}'::jsonb,
    captured_by UUID,
    captured_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (tenant_id, run_id, bundle_type)
);

CREATE INDEX IF NOT EXISTS idx_ai_trace_bundle_tenant_captured
    ON ai_trace_bundle (tenant_id, captured_at DESC);

CREATE INDEX IF NOT EXISTS idx_ai_trace_bundle_trace_id
    ON ai_trace_bundle (tenant_id, trace_id);

CREATE TABLE IF NOT EXISTS ai_trace_replay (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES sys_tenant(id) ON DELETE CASCADE,
    trace_bundle_id UUID NOT NULL REFERENCES ai_trace_bundle(id) ON DELETE CASCADE,
    source_run_id UUID NOT NULL REFERENCES ai_run(id) ON DELETE CASCADE,
    replay_run_id UUID REFERENCES ai_run(id) ON DELETE SET NULL,
    status TEXT NOT NULL DEFAULT 'planned',
    config JSONB NOT NULL DEFAULT '{}'::jsonb,
    result JSONB NOT NULL DEFAULT '{}'::jsonb,
    requested_by UUID,
    started_at TIMESTAMPTZ,
    finished_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_ai_trace_replay_bundle_created
    ON ai_trace_replay (trace_bundle_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_ai_trace_replay_tenant_status
    ON ai_trace_replay (tenant_id, status, created_at DESC);

CREATE TABLE IF NOT EXISTS ai_eval_capture (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES sys_tenant(id) ON DELETE CASCADE,
    trace_bundle_id UUID NOT NULL REFERENCES ai_trace_bundle(id) ON DELETE CASCADE,
    eval_dataset_id UUID REFERENCES ai_eval_dataset(id) ON DELETE SET NULL,
    eval_case_id UUID REFERENCES ai_eval_case(id) ON DELETE SET NULL,
    eval_run_id UUID REFERENCES ai_eval_run(id) ON DELETE SET NULL,
    capture_type TEXT NOT NULL DEFAULT 'trace_replay',
    status TEXT NOT NULL DEFAULT 'draft',
    input JSONB NOT NULL DEFAULT '{}'::jsonb,
    expected JSONB NOT NULL DEFAULT '{}'::jsonb,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_by UUID,
    applied_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_ai_eval_capture_bundle_created
    ON ai_eval_capture (trace_bundle_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_ai_eval_capture_tenant_status
    ON ai_eval_capture (tenant_id, status, created_at DESC);

INSERT INTO ai_observability_rule (tenant_id, metric_name, severity, threshold, runbook_url)
VALUES
    (
        '00000000-0000-0000-0000-000000000101',
        'trace_bundle_capture_failure',
        'warning',
        '{"max_failed_captures": 1}'::jsonb,
        'docs/PRODUCTION_HARDENING.md#trace-bundle-replay-eval-capture'
    ),
    (
        '00000000-0000-0000-0000-000000000101',
        'trace_replay_backlog',
        'warning',
        '{"max_planned_replays": 50}'::jsonb,
        'docs/PRODUCTION_HARDENING.md#trace-bundle-replay-eval-capture'
    )
ON CONFLICT (tenant_id, metric_name, severity) DO UPDATE SET
    threshold = EXCLUDED.threshold,
    runbook_url = EXCLUDED.runbook_url,
    enabled = true,
    updated_at = now();
