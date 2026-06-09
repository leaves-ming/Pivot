ALTER TABLE ai_trigger_event
    ADD COLUMN IF NOT EXISTS target_job_id UUID REFERENCES sys_job(id) ON DELETE SET NULL,
    ADD COLUMN IF NOT EXISTS retry_count INTEGER NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS max_retries INTEGER NOT NULL DEFAULT 3,
    ADD COLUMN IF NOT EXISTS dead_letter_at TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ NOT NULL DEFAULT now();

CREATE INDEX IF NOT EXISTS idx_ai_trigger_tenant_enabled
    ON ai_trigger (tenant_id, enabled, updated_at DESC);

CREATE INDEX IF NOT EXISTS idx_ai_trigger_event_tenant_status
    ON ai_trigger_event (tenant_id, status, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_ai_trigger_event_target_job
    ON ai_trigger_event (target_job_id)
    WHERE target_job_id IS NOT NULL;

UPDATE sys_tenant_role
SET permission_codes = array_append(permission_codes, 'ai:triggers:manage')
WHERE tenant_id = '00000000-0000-0000-0000-000000000101'
  AND code IN ('customer_admin', 'training_manager')
  AND NOT ('ai:triggers:manage' = ANY(permission_codes));
