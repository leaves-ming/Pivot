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
    '00000000-0000-0000-0000-000000019001',
    '00000000-0000-0000-0000-000000000101',
    'github_connector',
    'github',
    'user_token_or_github_app',
    '{
        "type": "object",
        "properties": {
            "credential_mode": {"type": "string", "enum": ["user_token", "github_app"]},
            "allowed_owners": {"type": "array", "items": {"type": "string"}},
            "default_branch": {"type": "string"}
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
VALUES
    (
        '00000000-0000-0000-0000-000000019101',
        '00000000-0000-0000-0000-000000000101',
        'github_repo_search',
        'GitHub Repo Search',
        'Searches repositories through the GitHub connector read credential.',
        'connector',
        '{"type": "object", "required": ["query"], "properties": {"query": {"type": "string"}}}'::jsonb,
        '{"type": "object", "required": ["repos"], "properties": {"repos": {"type": "array"}}}'::jsonb,
        'ai:tool:github_repo_search',
        'low',
        '{"mode": "auto"}'::jsonb,
        20,
        '{"connector": "github_connector", "operation": "repo_search"}'::jsonb,
        true
    ),
    (
        '00000000-0000-0000-0000-000000019102',
        '00000000-0000-0000-0000-000000000101',
        'github_read_file',
        'GitHub Read File',
        'Reads file content through the GitHub connector read credential.',
        'connector',
        '{"type": "object", "required": ["repo", "path"], "properties": {"repo": {"type": "string"}, "path": {"type": "string"}, "reference": {"type": "string"}}}'::jsonb,
        '{"type": "object", "required": ["repo", "path", "content"], "properties": {"repo": {"type": "string"}, "path": {"type": "string"}, "reference": {"type": "string"}, "content": {"type": "string"}}}'::jsonb,
        'ai:tool:github_read_file',
        'low',
        '{"mode": "auto"}'::jsonb,
        20,
        '{"connector": "github_connector", "operation": "read_file"}'::jsonb,
        true
    ),
    (
        '00000000-0000-0000-0000-000000019199',
        '00000000-0000-0000-0000-000000000101',
        'github_write_placeholder',
        'GitHub Write Placeholder',
        'High-risk placeholder for future GitHub issue and pull request write actions.',
        'connector',
        '{"type": "object", "required": ["operation"], "properties": {"operation": {"type": "string"}, "repo": {"type": "string"}}}'::jsonb,
        '{"type": "object", "properties": {"status": {"type": "string"}, "approval_required": {"type": "boolean"}}}'::jsonb,
        'ai:tool:github_write',
        'high',
        '{"mode": "manual", "required_for": ["execute"]}'::jsonb,
        30,
        '{"connector": "github_connector", "operation": "write_placeholder"}'::jsonb,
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
SET permission_codes = array_append(permission_codes, 'ai:connectors:github')
WHERE tenant_id = '00000000-0000-0000-0000-000000000101'
  AND code = 'customer_admin'
  AND NOT ('ai:connectors:github' = ANY(permission_codes));

UPDATE sys_tenant_role
SET permission_codes = array_append(permission_codes, 'ai:tool:github_repo_search')
WHERE tenant_id = '00000000-0000-0000-0000-000000000101'
  AND code = 'customer_admin'
  AND NOT ('ai:tool:github_repo_search' = ANY(permission_codes));

UPDATE sys_tenant_role
SET permission_codes = array_append(permission_codes, 'ai:tool:github_read_file')
WHERE tenant_id = '00000000-0000-0000-0000-000000000101'
  AND code = 'customer_admin'
  AND NOT ('ai:tool:github_read_file' = ANY(permission_codes));

UPDATE sys_tenant_role
SET permission_codes = array_append(permission_codes, 'ai:tool:github_write')
WHERE tenant_id = '00000000-0000-0000-0000-000000000101'
  AND code = 'customer_admin'
  AND NOT ('ai:tool:github_write' = ANY(permission_codes));
