CREATE INDEX IF NOT EXISTS idx_ai_mcp_server_tenant_enabled
    ON ai_mcp_server (tenant_id, enabled, updated_at DESC);

CREATE INDEX IF NOT EXISTS idx_ai_mcp_tool_server_discovered
    ON ai_mcp_tool (mcp_server_id, discovered_at DESC);

INSERT INTO ai_mcp_server (
    id,
    tenant_id,
    name,
    endpoint,
    enabled
)
VALUES (
    '00000000-0000-0000-0000-000000023001',
    '00000000-0000-0000-0000-000000000101',
    'Demo MCP Server',
    'http://127.0.0.1:7090/mcp',
    true
)
ON CONFLICT (id)
DO UPDATE SET
    name = EXCLUDED.name,
    endpoint = EXCLUDED.endpoint,
    enabled = EXCLUDED.enabled,
    updated_at = now();

INSERT INTO ai_mcp_tool (
    id,
    mcp_server_id,
    name,
    schema
)
VALUES (
    '00000000-0000-0000-0000-000000023101',
    '00000000-0000-0000-0000-000000023001',
    'registry.search',
    '{
        "input_schema": {
            "type": "object",
            "required": ["query"],
            "properties": {
                "query": {"type": "string"}
            }
        },
        "output_schema": {
            "type": "object",
            "required": ["items"],
            "properties": {
                "items": {"type": "array"}
            }
        }
    }'::jsonb
)
ON CONFLICT (mcp_server_id, name)
DO UPDATE SET
    schema = EXCLUDED.schema,
    discovered_at = now();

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
    '00000000-0000-0000-0000-000000023201',
    '00000000-0000-0000-0000-000000000101',
    'mcp_registry_search',
    'MCP Registry Search',
    'Proxy call skeleton for the discovered registry.search MCP tool.',
    'mcp',
    '{"type": "object", "required": ["query"], "properties": {"query": {"type": "string"}}}'::jsonb,
    '{"type": "object", "required": ["items"], "properties": {"items": {"type": "array"}, "server": {"type": "string"}, "tool": {"type": "string"}}}'::jsonb,
    'ai:tool:mcp_registry_search',
    'medium',
    '{"mode": "auto"}'::jsonb,
    20,
    '{"executor": "mcp_gateway", "mcp_server_id": "00000000-0000-0000-0000-000000023001", "mcp_tool_id": "00000000-0000-0000-0000-000000023101", "mcp_tool_name": "registry.search"}'::jsonb,
    true
)
ON CONFLICT (tenant_id, code)
DO UPDATE SET
    name = EXCLUDED.name,
    description = EXCLUDED.description,
    tool_type = EXCLUDED.tool_type,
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
SET permission_codes = array_append(permission_codes, 'ai:mcp:manage')
WHERE tenant_id = '00000000-0000-0000-0000-000000000101'
  AND code IN ('customer_admin', 'training_manager')
  AND NOT ('ai:mcp:manage' = ANY(permission_codes));

UPDATE sys_tenant_role
SET permission_codes = array_append(permission_codes, 'ai:tool:mcp_registry_search')
WHERE tenant_id = '00000000-0000-0000-0000-000000000101'
  AND code IN ('customer_admin', 'training_manager')
  AND NOT ('ai:tool:mcp_registry_search' = ANY(permission_codes));

UPDATE sys_tenant_role
SET permission_codes = array_append(permission_codes, 'ai:tool:mcp_training_lookup')
WHERE tenant_id = '00000000-0000-0000-0000-000000000101'
  AND code IN ('customer_admin', 'training_manager')
  AND NOT ('ai:tool:mcp_training_lookup' = ANY(permission_codes));
