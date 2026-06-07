CREATE TABLE IF NOT EXISTS ai_feishu_group_config (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES sys_tenant(id) ON DELETE CASCADE,
    connector_id UUID NOT NULL REFERENCES ai_connector(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    chat_id TEXT NOT NULL,
    message_template TEXT NOT NULL DEFAULT '{{message}}',
    enabled BOOLEAN NOT NULL DEFAULT true,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (tenant_id, connector_id, chat_id)
);

CREATE INDEX IF NOT EXISTS idx_ai_feishu_group_config_tenant_enabled
    ON ai_feishu_group_config (tenant_id, enabled, updated_at DESC);

INSERT INTO ai_connector (
    id,
    tenant_id,
    code,
    provider,
    auth_type,
    config_schema,
    enabled
)
VALUES (
    '00000000-0000-0000-0000-000000020001',
    '00000000-0000-0000-0000-000000000101',
    'feishu_connector',
    'feishu',
    'app_credential',
    '{
        "type": "object",
        "required": ["app_id", "app_secret"],
        "properties": {
            "app_id": {"type": "string"},
            "app_secret": {"type": "string"},
            "default_chat_id": {"type": "string"},
            "scopes": {"type": "array", "items": {"type": "string"}}
        }
    }'::jsonb,
    true
)
ON CONFLICT (tenant_id, code)
DO UPDATE SET
    provider = EXCLUDED.provider,
    auth_type = EXCLUDED.auth_type,
    config_schema = EXCLUDED.config_schema,
    enabled = EXCLUDED.enabled,
    updated_at = now();

INSERT INTO ai_feishu_group_config (
    id,
    tenant_id,
    connector_id,
    name,
    chat_id,
    message_template,
    enabled,
    metadata
)
SELECT
    '00000000-0000-0000-0000-000000020101',
    connector.tenant_id,
    connector.id,
    'Training Required Group',
    'oc_pivot_training_demo',
    '【Pivot Training】{{title}}: {{message}}',
    true,
    '{"purpose": "training_notification", "mode": "mock"}'::jsonb
FROM ai_connector connector
WHERE connector.tenant_id = '00000000-0000-0000-0000-000000000101'
  AND connector.code = 'feishu_connector'
ON CONFLICT (tenant_id, connector_id, chat_id)
DO UPDATE SET
    name = EXCLUDED.name,
    message_template = EXCLUDED.message_template,
    enabled = EXCLUDED.enabled,
    metadata = EXCLUDED.metadata,
    updated_at = now();

UPDATE ai_tool
SET name = 'Feishu Notify',
    description = 'Sends an audit-backed mock Feishu group notification through the Feishu connector.',
    tool_type = 'connector',
    permission_code = 'ai:tool:feishu_notify',
    risk_level = 'medium',
    approval_policy = '{"mode": "auto", "manual_allowed": true}'::jsonb,
    timeout_seconds = 20,
    input_schema = '{
        "type": "object",
        "required": ["message"],
        "properties": {
            "message": {"type": "string"},
            "title": {"type": "string"},
            "chat_id": {"type": "string"},
            "task_id": {"type": "string"},
            "user_id": {"type": "string"}
        }
    }'::jsonb,
    output_schema = '{
        "type": "object",
        "required": ["delivery_id", "status"],
        "properties": {
            "delivery_id": {"type": "string"},
            "status": {"type": "string"},
            "chat_id": {"type": "string"},
            "message": {"type": "string"},
            "tool_call_id": {"type": "string"},
            "notification_id": {"type": "string"},
            "approval_required": {"type": "boolean"}
        }
    }'::jsonb,
    metadata = '{"executor": "feishu_connector", "connector": "feishu_connector", "operation": "send_message", "delivery": "mock"}'::jsonb,
    enabled = true,
    updated_at = now()
WHERE tenant_id = '00000000-0000-0000-0000-000000000101'
  AND code = 'feishu_notify';

UPDATE sys_tenant_role
SET permission_codes = array_append(permission_codes, 'ai:connectors:feishu')
WHERE tenant_id = '00000000-0000-0000-0000-000000000101'
  AND code IN ('customer_admin', 'training_manager')
  AND NOT ('ai:connectors:feishu' = ANY(permission_codes));

UPDATE sys_tenant_role
SET permission_codes = array_append(permission_codes, 'ai:tool:feishu_notify')
WHERE tenant_id = '00000000-0000-0000-0000-000000000101'
  AND code IN ('customer_admin', 'training_manager')
  AND NOT ('ai:tool:feishu_notify' = ANY(permission_codes));
