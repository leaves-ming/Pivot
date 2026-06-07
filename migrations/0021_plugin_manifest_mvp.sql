CREATE INDEX IF NOT EXISTS idx_ai_plugin_version_plugin_created
    ON ai_plugin_version (plugin_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_ai_plugin_installation_tenant_enabled
    ON ai_plugin_installation (tenant_id, enabled, installed_at DESC);

CREATE INDEX IF NOT EXISTS idx_ai_plugin_capability_version_type
    ON ai_plugin_capability (plugin_version_id, capability_type, capability_ref);

INSERT INTO ai_plugin (
    id,
    code,
    name,
    publisher
)
VALUES (
    '00000000-0000-0000-0000-000000021001',
    'training-reminder-plugin',
    'Training Reminder Plugin',
    'Pivot'
)
ON CONFLICT (code)
DO UPDATE SET
    name = EXCLUDED.name,
    publisher = EXCLUDED.publisher;

INSERT INTO ai_plugin_version (
    id,
    plugin_id,
    version,
    manifest
)
VALUES (
    '00000000-0000-0000-0000-000000021101',
    '00000000-0000-0000-0000-000000021001',
    '0.1.0',
    '{
        "schema_version": "plugin.v1",
        "id": "training-reminder-plugin",
        "name": "Training Reminder Plugin",
        "version": "0.1.0",
        "publisher": "Pivot",
        "description": "Local plugin for sending audit-backed training reminders.",
        "capabilities": [
            {
                "capability_type": "tool",
                "capability_ref": "feishu_notify",
                "manifest": {
                    "operation": "send_message",
                    "connector": "feishu_connector"
                }
            }
        ],
        "permissions": [
            {
                "code": "ai:tool:feishu_notify",
                "required": true,
                "reason": "send training reminders to configured Feishu groups"
            }
        ]
    }'::jsonb
)
ON CONFLICT (plugin_id, version)
DO UPDATE SET manifest = EXCLUDED.manifest;

INSERT INTO ai_plugin_capability (
    id,
    plugin_version_id,
    capability_type,
    capability_ref,
    manifest
)
VALUES (
    '00000000-0000-0000-0000-000000021201',
    '00000000-0000-0000-0000-000000021101',
    'tool',
    'feishu_notify',
    '{"operation": "send_message", "connector": "feishu_connector"}'::jsonb
)
ON CONFLICT (id)
DO UPDATE SET
    capability_type = EXCLUDED.capability_type,
    capability_ref = EXCLUDED.capability_ref,
    manifest = EXCLUDED.manifest;

INSERT INTO ai_plugin_installation (
    id,
    tenant_id,
    plugin_id,
    plugin_version_id,
    enabled,
    permission_grants,
    installed_by
)
VALUES (
    '00000000-0000-0000-0000-000000021301',
    '00000000-0000-0000-0000-000000000101',
    '00000000-0000-0000-0000-000000021001',
    '00000000-0000-0000-0000-000000021101',
    true,
    '{"permissions": ["ai:tool:feishu_notify"]}'::jsonb,
    '00000000-0000-0000-0000-000000009001'
)
ON CONFLICT (tenant_id, plugin_id)
DO UPDATE SET
    plugin_version_id = EXCLUDED.plugin_version_id,
    enabled = EXCLUDED.enabled,
    permission_grants = EXCLUDED.permission_grants;

UPDATE sys_tenant_role
SET permission_codes = array_append(permission_codes, 'ai:plugins:manage')
WHERE tenant_id = '00000000-0000-0000-0000-000000000101'
  AND code IN ('customer_admin', 'training_manager')
  AND NOT ('ai:plugins:manage' = ANY(permission_codes));
