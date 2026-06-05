INSERT INTO sys_tenant (id, code, name, status)
VALUES (
    '00000000-0000-0000-0000-000000000102',
    'demo-isolated',
    'Demo Isolated Tenant',
    'active'
)
ON CONFLICT (code) DO NOTHING;

INSERT INTO sys_tenant_user (id, tenant_id, user_id, display_name, status)
VALUES
    (
        '00000000-0000-0000-0000-000000001004',
        '00000000-0000-0000-0000-000000000101',
        '00000000-0000-0000-0000-000000009003',
        'Demo Training Manager',
        'active'
    ),
    (
        '00000000-0000-0000-0000-000000001201',
        '00000000-0000-0000-0000-000000000102',
        '00000000-0000-0000-0000-000000009004',
        'Isolated Tenant Admin',
        'active'
    )
ON CONFLICT (tenant_id, user_id) DO NOTHING;

INSERT INTO sys_tenant_role (id, tenant_id, code, name, permission_codes)
VALUES (
    '00000000-0000-0000-0000-000000001201',
    '00000000-0000-0000-0000-000000000102',
    'customer_admin',
    'Customer Admin',
    ARRAY[
        'ai:dashboard:view',
        'ai:knowledge:read',
        'ai:runs:view'
    ]
)
ON CONFLICT (tenant_id, code) DO NOTHING;

INSERT INTO sys_tenant_user_role (tenant_user_id, role_id)
VALUES
    (
        '00000000-0000-0000-0000-000000001004',
        '00000000-0000-0000-0000-000000001102'
    ),
    (
        '00000000-0000-0000-0000-000000001201',
        '00000000-0000-0000-0000-000000001201'
    )
ON CONFLICT DO NOTHING;

INSERT INTO ai_model_route (id, tenant_id, task, model_kind, model_profile_id, priority, enabled)
VALUES
    (
        '00000000-0000-0000-0000-000000003011',
        '00000000-0000-0000-0000-000000000102',
        'rag.answer',
        'llm',
        '00000000-0000-0000-0000-000000002003',
        100,
        true
    ),
    (
        '00000000-0000-0000-0000-000000003012',
        '00000000-0000-0000-0000-000000000102',
        'rag.embedding',
        'embedding',
        '00000000-0000-0000-0000-000000002004',
        100,
        true
    ),
    (
        '00000000-0000-0000-0000-000000003013',
        '00000000-0000-0000-0000-000000000102',
        'rag.rerank',
        'rerank',
        '00000000-0000-0000-0000-000000002005',
        100,
        true
    )
ON CONFLICT DO NOTHING;

