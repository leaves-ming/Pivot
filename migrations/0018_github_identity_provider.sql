CREATE INDEX IF NOT EXISTS idx_sys_external_account_user_provider
    ON sys_external_account (tenant_id, user_id, provider_id, updated_at DESC);

CREATE INDEX IF NOT EXISTS idx_sys_oauth_state_provider_created
    ON sys_oauth_state (provider_id, created_at DESC);

INSERT INTO sys_identity_provider (
    id,
    tenant_id,
    provider_type,
    name,
    client_id,
    allowed_domains,
    tenant_policy,
    enabled
)
VALUES (
    '00000000-0000-0000-0000-000000018001',
    '00000000-0000-0000-0000-000000000101',
    'github',
    'GitHub Demo OAuth',
    'pivot-github-client-dev',
    ARRAY['pivot.local'],
    '{
        "require_verified_email": true,
        "allowed_orgs": [],
        "requested_scopes": ["read:user", "user:email"],
        "repo_access_granted": false,
        "repo_permission_source": "not_requested"
    }'::jsonb,
    true
)
ON CONFLICT (id)
DO UPDATE SET
    client_id = EXCLUDED.client_id,
    allowed_domains = EXCLUDED.allowed_domains,
    tenant_policy = EXCLUDED.tenant_policy,
    enabled = EXCLUDED.enabled,
    updated_at = now();
