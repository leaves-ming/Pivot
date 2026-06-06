ALTER TABLE ai_tool
    ADD COLUMN IF NOT EXISTS description TEXT,
    ADD COLUMN IF NOT EXISTS timeout_seconds INTEGER NOT NULL DEFAULT 30,
    ADD COLUMN IF NOT EXISTS metadata JSONB NOT NULL DEFAULT '{}'::jsonb;

ALTER TABLE ai_tool_call
    ADD COLUMN IF NOT EXISTS error_message TEXT,
    ADD COLUMN IF NOT EXISTS metadata JSONB NOT NULL DEFAULT '{}'::jsonb;

CREATE INDEX IF NOT EXISTS idx_ai_tool_tenant_enabled
    ON ai_tool (tenant_id, enabled, updated_at DESC);

CREATE INDEX IF NOT EXISTS idx_ai_tool_call_tenant_created
    ON ai_tool_call (tenant_id, created_at DESC);

UPDATE ai_tool
SET timeout_seconds = 15,
    description = COALESCE(description, 'Reads knowledge chunks for RAG and training workflows.'),
    approval_policy = '{"mode": "auto"}'::jsonb,
    metadata = metadata || '{"executor": "mock_function"}'::jsonb,
    updated_at = now()
WHERE tenant_id = '00000000-0000-0000-0000-000000000101'
  AND code IN ('knowledge_retrieval', 'registry_mock_tool');

UPDATE ai_tool
SET timeout_seconds = 30,
    description = COALESCE(description, 'Audit-only mock for high-risk Feishu notification delivery.'),
    approval_policy = '{"mode": "manual", "required_for": ["execute"]}'::jsonb,
    metadata = metadata || '{"executor": "mock_connector", "delivery": "audit_only"}'::jsonb,
    updated_at = now()
WHERE tenant_id = '00000000-0000-0000-0000-000000000101'
  AND code = 'feishu_notify';

INSERT INTO ai_tool (
    id,
    tenant_id,
    code,
    name,
    description,
    tool_type,
    input_schema,
    output_schema,
    permission_code,
    risk_level,
    approval_policy,
    timeout_seconds,
    metadata,
    enabled
)
VALUES (
    '00000000-0000-0000-0000-000000016001',
    '00000000-0000-0000-0000-000000000101',
    'mock_echo',
    'Mock Echo',
    'Echoes input through the mock function executor for registry smoke tests.',
    'function',
    '{"type": "object", "required": ["message"], "properties": {"message": {"type": "string"}, "tag": {"type": "string"}}}'::jsonb,
    '{"type": "object", "required": ["result"], "properties": {"result": {"type": "string"}, "echo": {"type": "object"}}}'::jsonb,
    'ai:tools:manage',
    'low',
    '{"mode": "auto"}'::jsonb,
    10,
    '{"executor": "mock_function"}'::jsonb,
    true
)
ON CONFLICT (tenant_id, code)
DO UPDATE SET
    name = EXCLUDED.name,
    description = EXCLUDED.description,
    input_schema = EXCLUDED.input_schema,
    output_schema = EXCLUDED.output_schema,
    permission_code = EXCLUDED.permission_code,
    risk_level = EXCLUDED.risk_level,
    approval_policy = EXCLUDED.approval_policy,
    timeout_seconds = EXCLUDED.timeout_seconds,
    metadata = EXCLUDED.metadata,
    enabled = EXCLUDED.enabled,
    updated_at = now();

UPDATE sys_tenant_role
SET permission_codes = array_append(permission_codes, 'ai:tools:manage')
WHERE tenant_id = '00000000-0000-0000-0000-000000000101'
  AND code IN ('customer_admin', 'training_manager')
  AND NOT ('ai:tools:manage' = ANY(permission_codes));

UPDATE sys_tenant_role
SET permission_codes = array_append(permission_codes, 'ai:tool:feishu_notify')
WHERE tenant_id = '00000000-0000-0000-0000-000000000101'
  AND code = 'customer_admin'
  AND NOT ('ai:tool:feishu_notify' = ANY(permission_codes));
