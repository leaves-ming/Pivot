CREATE TABLE IF NOT EXISTS ai_agent_run_queue (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES sys_tenant(id) ON DELETE CASCADE,
    agent_run_id UUID NOT NULL REFERENCES ai_agent_run(id) ON DELETE CASCADE,
    run_id UUID NOT NULL REFERENCES ai_run(id) ON DELETE CASCADE,
    queue TEXT NOT NULL DEFAULT 'agent',
    status TEXT NOT NULL DEFAULT 'queued',
    priority INTEGER NOT NULL DEFAULT 100,
    attempt_count INTEGER NOT NULL DEFAULT 0,
    max_attempts INTEGER NOT NULL DEFAULT 3,
    run_after TIMESTAMPTZ NOT NULL DEFAULT now(),
    locked_by TEXT,
    locked_at TIMESTAMPTZ,
    heartbeat_at TIMESTAMPTZ,
    completed_at TIMESTAMPTZ,
    error_message TEXT,
    payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (agent_run_id)
);

CREATE INDEX IF NOT EXISTS idx_ai_agent_run_queue_claim
    ON ai_agent_run_queue (queue, status, run_after, priority DESC, created_at ASC);

CREATE INDEX IF NOT EXISTS idx_ai_agent_run_queue_run
    ON ai_agent_run_queue (tenant_id, run_id, status);

CREATE TABLE IF NOT EXISTS ai_agent_queue_outbox (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES sys_tenant(id) ON DELETE CASCADE,
    agent_run_id UUID NOT NULL REFERENCES ai_agent_run(id) ON DELETE CASCADE,
    run_id UUID NOT NULL REFERENCES ai_run(id) ON DELETE CASCADE,
    event_type TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    publish_after TIMESTAMPTZ NOT NULL DEFAULT now(),
    locked_by TEXT,
    locked_at TIMESTAMPTZ,
    published_at TIMESTAMPTZ,
    attempt_count INTEGER NOT NULL DEFAULT 0,
    error_message TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_ai_agent_queue_outbox_pending
    ON ai_agent_queue_outbox (status, publish_after, created_at ASC);

CREATE INDEX IF NOT EXISTS idx_ai_agent_queue_outbox_run
    ON ai_agent_queue_outbox (tenant_id, agent_run_id, created_at ASC);

CREATE TABLE IF NOT EXISTS ai_provider_call_lease (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES sys_tenant(id) ON DELETE CASCADE,
    run_id UUID NOT NULL REFERENCES ai_run(id) ON DELETE CASCADE,
    agent_run_id UUID REFERENCES ai_agent_run(id) ON DELETE CASCADE,
    step_id UUID REFERENCES ai_run_step(id) ON DELETE SET NULL,
    model_profile_id UUID REFERENCES ai_model_profile(id),
    provider_type TEXT NOT NULL,
    provider_request_id TEXT,
    lease_owner TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'active',
    heartbeat_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at TIMESTAMPTZ NOT NULL DEFAULT now() + interval '5 minutes',
    cancel_requested_at TIMESTAMPTZ,
    completed_at TIMESTAMPTZ,
    error_message TEXT,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_ai_provider_call_lease_request
    ON ai_provider_call_lease (provider_request_id)
    WHERE provider_request_id IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_ai_provider_call_lease_active
    ON ai_provider_call_lease (tenant_id, status, expires_at)
    WHERE status IN ('active', 'cancelling');

CREATE INDEX IF NOT EXISTS idx_ai_provider_call_lease_run
    ON ai_provider_call_lease (run_id, created_at DESC);

CREATE TABLE IF NOT EXISTS ai_agent_turn_item (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES sys_tenant(id) ON DELETE CASCADE,
    agent_run_id UUID NOT NULL REFERENCES ai_agent_run(id) ON DELETE CASCADE,
    run_id UUID NOT NULL REFERENCES ai_run(id) ON DELETE CASCADE,
    step_id UUID REFERENCES ai_run_step(id) ON DELETE SET NULL,
    sequence_no BIGINT NOT NULL,
    parent_sequence_no BIGINT,
    item_type TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'completed',
    payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    provider_request_id TEXT,
    tool_call_id UUID REFERENCES ai_tool_call(id) ON DELETE SET NULL,
    created_by UUID,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (agent_run_id, sequence_no)
);

CREATE INDEX IF NOT EXISTS idx_ai_agent_turn_item_run_seq
    ON ai_agent_turn_item (agent_run_id, sequence_no ASC);

CREATE INDEX IF NOT EXISTS idx_ai_agent_turn_item_type
    ON ai_agent_turn_item (tenant_id, item_type, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_ai_agent_turn_item_provider_request
    ON ai_agent_turn_item (provider_request_id)
    WHERE provider_request_id IS NOT NULL;

INSERT INTO ai_agent_tool_binding (
    agent_id,
    tool_id,
    policy,
    enabled
)
SELECT
    '00000000-0000-0000-0000-000000024001'::uuid,
    tool.id,
    '{"intent": "tool_call", "max_retries": 0, "runtime_smoke": "approval"}'::jsonb,
    true
FROM ai_tool tool
WHERE tool.tenant_id = '00000000-0000-0000-0000-000000000101'
  AND tool.code = 'github_write_placeholder'
ON CONFLICT (agent_id, tool_id)
DO UPDATE SET policy = EXCLUDED.policy, enabled = EXCLUDED.enabled;

UPDATE sys_tenant_role
SET permission_codes = array_append(permission_codes, 'ai:tool:github_write')
WHERE tenant_id = '00000000-0000-0000-0000-000000000101'
  AND code IN ('customer_admin', 'training_manager')
  AND NOT ('ai:tool:github_write' = ANY(permission_codes));
