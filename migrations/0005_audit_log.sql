CREATE TABLE IF NOT EXISTS sys_audit_log (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID REFERENCES sys_tenant(id) ON DELETE SET NULL,
    actor_user_id UUID,
    actor_type TEXT NOT NULL DEFAULT 'user',
    action TEXT NOT NULL,
    resource_type TEXT,
    resource_id UUID,
    outcome TEXT NOT NULL,
    request_id TEXT,
    trace_id TEXT,
    ip_address INET,
    user_agent TEXT,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_sys_audit_log_tenant_time
    ON sys_audit_log (tenant_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_sys_audit_log_resource
    ON sys_audit_log (tenant_id, resource_type, resource_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_sys_audit_log_action_time
    ON sys_audit_log (action, created_at DESC);

