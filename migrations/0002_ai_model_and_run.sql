CREATE TABLE IF NOT EXISTS ai_model_provider (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID REFERENCES sys_tenant(id) ON DELETE CASCADE,
    provider_type TEXT NOT NULL,
    name TEXT NOT NULL,
    enabled BOOLEAN NOT NULL DEFAULT true,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS ai_model_deployment (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    provider_id UUID NOT NULL REFERENCES ai_model_provider(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    endpoint TEXT NOT NULL,
    network_zone TEXT NOT NULL DEFAULT 'public',
    credential_ref UUID REFERENCES sys_secret(id),
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    enabled BOOLEAN NOT NULL DEFAULT true,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS ai_model_profile (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    deployment_id UUID NOT NULL REFERENCES ai_model_deployment(id) ON DELETE CASCADE,
    model_name TEXT NOT NULL,
    model_kind TEXT NOT NULL,
    capabilities JSONB NOT NULL DEFAULT '{}'::jsonb,
    limits JSONB NOT NULL DEFAULT '{}'::jsonb,
    embedding_spec JSONB NOT NULL DEFAULT '{}'::jsonb,
    rerank_spec JSONB NOT NULL DEFAULT '{}'::jsonb,
    cost_spec JSONB NOT NULL DEFAULT '{}'::jsonb,
    fallback_policy JSONB NOT NULL DEFAULT '{}'::jsonb,
    enabled BOOLEAN NOT NULL DEFAULT true,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS ai_model_credential (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID REFERENCES sys_tenant(id) ON DELETE CASCADE,
    deployment_id UUID NOT NULL REFERENCES ai_model_deployment(id) ON DELETE CASCADE,
    credential_ref UUID NOT NULL REFERENCES sys_secret(id),
    scope_type TEXT NOT NULL,
    scope_id UUID,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (deployment_id, scope_type, scope_id)
);

CREATE TABLE IF NOT EXISTS ai_model_route (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID REFERENCES sys_tenant(id) ON DELETE CASCADE,
    app_id UUID,
    skill_id UUID,
    task TEXT NOT NULL,
    model_kind TEXT NOT NULL,
    model_profile_id UUID NOT NULL REFERENCES ai_model_profile(id),
    priority INTEGER NOT NULL DEFAULT 100,
    enabled BOOLEAN NOT NULL DEFAULT true,
    policy JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_ai_model_route_lookup
    ON ai_model_route (tenant_id, app_id, skill_id, task, model_kind, enabled, priority);

CREATE TABLE IF NOT EXISTS ai_model_health_check (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    model_profile_id UUID NOT NULL REFERENCES ai_model_profile(id) ON DELETE CASCADE,
    status TEXT NOT NULL,
    latency_ms INTEGER,
    error_message TEXT,
    checked_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb
);

CREATE TABLE IF NOT EXISTS ai_model_usage (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES sys_tenant(id) ON DELETE CASCADE,
    app_id UUID,
    run_id UUID,
    model_profile_id UUID NOT NULL REFERENCES ai_model_profile(id),
    task TEXT NOT NULL,
    input_units BIGINT NOT NULL DEFAULT 0,
    output_units BIGINT NOT NULL DEFAULT 0,
    estimated_cost NUMERIC(18, 8),
    latency_ms INTEGER,
    status TEXT NOT NULL,
    occurred_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb
);

CREATE INDEX IF NOT EXISTS idx_ai_model_usage_tenant_time
    ON ai_model_usage (tenant_id, occurred_at DESC);

CREATE TABLE IF NOT EXISTS ai_run (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES sys_tenant(id) ON DELETE CASCADE,
    app_id UUID,
    run_type TEXT NOT NULL,
    status TEXT NOT NULL,
    source_type TEXT,
    source_id UUID,
    created_by UUID,
    budget_policy JSONB NOT NULL DEFAULT '{}'::jsonb,
    trace_id TEXT NOT NULL,
    cost NUMERIC(18, 8),
    latency_ms INTEGER,
    started_at TIMESTAMPTZ,
    finished_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_ai_run_tenant_status_time
    ON ai_run (tenant_id, status, created_at DESC);

CREATE TABLE IF NOT EXISTS ai_run_step (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    run_id UUID NOT NULL REFERENCES ai_run(id) ON DELETE CASCADE,
    parent_step_id UUID REFERENCES ai_run_step(id),
    step_type TEXT NOT NULL,
    status TEXT NOT NULL,
    input_ref TEXT,
    output_ref TEXT,
    tool_call_id UUID,
    model_profile_id UUID REFERENCES ai_model_profile(id),
    retry_count INTEGER NOT NULL DEFAULT 0,
    cost NUMERIC(18, 8),
    latency_ms INTEGER,
    started_at TIMESTAMPTZ,
    finished_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_ai_run_step_run
    ON ai_run_step (run_id, created_at);

CREATE TABLE IF NOT EXISTS ai_run_event (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    run_id UUID NOT NULL REFERENCES ai_run(id) ON DELETE CASCADE,
    step_id UUID REFERENCES ai_run_step(id) ON DELETE SET NULL,
    event_type TEXT NOT NULL,
    sequence_no BIGINT NOT NULL,
    payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    payload_ref TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (run_id, sequence_no)
);

CREATE INDEX IF NOT EXISTS idx_ai_run_event_run_seq
    ON ai_run_event (run_id, sequence_no);

CREATE TABLE IF NOT EXISTS ai_run_pause (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    run_id UUID NOT NULL REFERENCES ai_run(id) ON DELETE CASCADE,
    step_id UUID REFERENCES ai_run_step(id) ON DELETE SET NULL,
    pause_reason TEXT NOT NULL,
    requested_input_schema JSONB NOT NULL DEFAULT '{}'::jsonb,
    resume_token_hash TEXT NOT NULL,
    expires_at TIMESTAMPTZ,
    resumed_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

