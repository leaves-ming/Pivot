INSERT INTO ai_agent_tool_binding (
    agent_id,
    tool_id,
    policy,
    enabled
)
SELECT
    '00000000-0000-0000-0000-000000024001'::uuid,
    tool.id,
    jsonb_build_object(
        'intent',
        'code_search',
        'max_retries',
        1,
        'mode',
        'read_only'
    ),
    true
FROM ai_tool tool
WHERE tool.tenant_id = '00000000-0000-0000-0000-000000000101'
  AND tool.code = 'github_read_file'
ON CONFLICT (agent_id, tool_id)
DO UPDATE SET policy = EXCLUDED.policy, enabled = EXCLUDED.enabled;

UPDATE sys_tenant_role
SET permission_codes = array(
    SELECT DISTINCT permission
    FROM unnest(permission_codes || ARRAY['ai:tool:github_read_file']) AS permissions(permission)
)
WHERE tenant_id = '00000000-0000-0000-0000-000000000101'
  AND code IN ('customer_admin', 'training_manager')
  AND NOT ('ai:tool:github_read_file' = ANY(permission_codes));
