CREATE INDEX IF NOT EXISTS idx_sys_resource_permission_parent_lookup
    ON sys_resource_permission (tenant_id, parent_resource_type, parent_resource_id)
    WHERE parent_resource_type IS NOT NULL AND parent_resource_id IS NOT NULL;

INSERT INTO sys_resource_permission (
    id,
    tenant_id,
    resource_type,
    resource_id,
    parent_resource_type,
    parent_resource_id,
    subject_type,
    subject_id,
    permission,
    effect,
    inherited
)
VALUES
    (
        '00000000-0000-0000-0000-000000010101',
        '00000000-0000-0000-0000-000000000101',
        'ai_chunk',
        '00000000-0000-0000-0000-000000006901',
        'ai_dataset',
        '00000000-0000-0000-0000-000000006101',
        'user',
        '00000000-0000-0000-0000-000000009999',
        'read',
        'allow',
        true
    ),
    (
        '00000000-0000-0000-0000-000000010102',
        '00000000-0000-0000-0000-000000000101',
        'ai_chunk',
        '00000000-0000-0000-0000-000000006902',
        'ai_dataset',
        '00000000-0000-0000-0000-000000006101',
        'user',
        '00000000-0000-0000-0000-000000009999',
        'read',
        'allow',
        true
    ),
    (
        '00000000-0000-0000-0000-000000010103',
        '00000000-0000-0000-0000-000000000101',
        'ai_chunk',
        '00000000-0000-0000-0000-000000006902',
        NULL,
        NULL,
        'role',
        '00000000-0000-0000-0000-000000001103',
        'read',
        'deny',
        false
    )
ON CONFLICT (tenant_id, resource_type, resource_id, subject_type, subject_id, permission)
DO UPDATE SET
    parent_resource_type = EXCLUDED.parent_resource_type,
    parent_resource_id = EXCLUDED.parent_resource_id,
    effect = EXCLUDED.effect,
    inherited = EXCLUDED.inherited;
