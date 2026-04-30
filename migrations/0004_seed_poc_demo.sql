INSERT INTO sys_tenant (id, code, name, status)
VALUES
    ('00000000-0000-0000-0000-000000000001', 'platform', 'Pivot Platform', 'active'),
    ('00000000-0000-0000-0000-000000000101', 'demo', 'Demo Tenant', 'active')
ON CONFLICT (code) DO NOTHING;

INSERT INTO sys_tenant_user (id, tenant_id, user_id, display_name, status)
VALUES
    (
        '00000000-0000-0000-0000-000000001001',
        '00000000-0000-0000-0000-000000000101',
        '00000000-0000-0000-0000-000000009001',
        'Demo Admin',
        'active'
    ),
    (
        '00000000-0000-0000-0000-000000001002',
        '00000000-0000-0000-0000-000000000101',
        '00000000-0000-0000-0000-000000009002',
        'Demo Employee',
        'active'
    )
ON CONFLICT (tenant_id, user_id) DO NOTHING;

INSERT INTO sys_tenant_role (id, tenant_id, code, name, permission_codes)
VALUES
    (
        '00000000-0000-0000-0000-000000001101',
        '00000000-0000-0000-0000-000000000101',
        'customer_admin',
        'Customer Admin',
        ARRAY[
            'ai:dashboard:view',
            'ai:models:manage',
            'ai:knowledge:manage',
            'ai:apps:manage',
            'ai:runs:view',
            'ai:evals:manage'
        ]
    ),
    (
        '00000000-0000-0000-0000-000000001102',
        '00000000-0000-0000-0000-000000000101',
        'training_manager',
        'Training Manager',
        ARRAY[
            'training:tasks:manage',
            'training:records:view',
            'ai:knowledge:read',
            'ai:runs:view'
        ]
    ),
    (
        '00000000-0000-0000-0000-000000001103',
        '00000000-0000-0000-0000-000000000101',
        'employee',
        'Employee',
        ARRAY[
            'training:tasks:view',
            'training:ask',
            'training:quiz:answer',
            'training:records:self'
        ]
    )
ON CONFLICT (tenant_id, code) DO NOTHING;

INSERT INTO sys_tenant_user_role (tenant_user_id, role_id)
VALUES
    ('00000000-0000-0000-0000-000000001001', '00000000-0000-0000-0000-000000001101'),
    ('00000000-0000-0000-0000-000000001002', '00000000-0000-0000-0000-000000001103')
ON CONFLICT DO NOTHING;

INSERT INTO ai_model_provider (id, tenant_id, provider_type, name, enabled)
VALUES (
    '00000000-0000-0000-0000-000000002001',
    NULL,
    'openai-compatible',
    'Demo OpenAI Compatible Provider',
    true
)
ON CONFLICT DO NOTHING;

INSERT INTO ai_model_deployment (id, provider_id, name, endpoint, network_zone, enabled)
VALUES (
    '00000000-0000-0000-0000-000000002002',
    '00000000-0000-0000-0000-000000002001',
    'demo-public-api',
    'https://api.example.com/v1',
    'public',
    true
)
ON CONFLICT DO NOTHING;

INSERT INTO ai_model_profile (
    id,
    deployment_id,
    model_name,
    model_kind,
    capabilities,
    limits,
    embedding_spec,
    rerank_spec,
    cost_spec,
    enabled
)
VALUES
    (
        '00000000-0000-0000-0000-000000002003',
        '00000000-0000-0000-0000-000000002002',
        'demo-chat-model',
        'llm',
        '{"streaming": true, "tool_calling": true, "json_mode": true}'::jsonb,
        '{"context_window": 32768, "max_output_tokens": 4096}'::jsonb,
        '{}'::jsonb,
        '{}'::jsonb,
        '{"unit": "token", "input_per_1k": 0, "output_per_1k": 0}'::jsonb,
        true
    ),
    (
        '00000000-0000-0000-0000-000000002004',
        '00000000-0000-0000-0000-000000002002',
        'demo-embedding-model',
        'embedding',
        '{"batch": true}'::jsonb,
        '{"batch_size": 64}'::jsonb,
        '{"dimension": 1024, "normalize": true, "distance_metric": "cosine"}'::jsonb,
        '{}'::jsonb,
        '{"unit": "vector", "per_1k": 0}'::jsonb,
        true
    ),
    (
        '00000000-0000-0000-0000-000000002005',
        '00000000-0000-0000-0000-000000002002',
        'demo-rerank-model',
        'rerank',
        '{}'::jsonb,
        '{"max_candidates": 100}'::jsonb,
        '{}'::jsonb,
        '{"top_n": 8, "score_direction": "higher_is_better"}'::jsonb,
        '{"unit": "request", "per_1k": 0}'::jsonb,
        true
    )
ON CONFLICT DO NOTHING;

INSERT INTO ai_app (id, tenant_id, code, name, app_type, brand_config, default_config, visibility)
VALUES (
    '00000000-0000-0000-0000-000000004001',
    '00000000-0000-0000-0000-000000000101',
    'training-demo',
    'Demo Training App',
    'training',
    '{"name": "Pivot Training", "primary_color": "#2563eb"}'::jsonb,
    '{"entry": "apps/training-web"}'::jsonb,
    'tenant'
)
ON CONFLICT (tenant_id, code) DO NOTHING;

INSERT INTO ai_model_route (id, tenant_id, app_id, task, model_kind, model_profile_id, priority, enabled)
VALUES
    (
        '00000000-0000-0000-0000-000000003001',
        '00000000-0000-0000-0000-000000000101',
        '00000000-0000-0000-0000-000000004001',
        'rag.answer',
        'llm',
        '00000000-0000-0000-0000-000000002003',
        100,
        true
    ),
    (
        '00000000-0000-0000-0000-000000003002',
        '00000000-0000-0000-0000-000000000101',
        '00000000-0000-0000-0000-000000004001',
        'rag.embedding',
        'embedding',
        '00000000-0000-0000-0000-000000002004',
        100,
        true
    ),
    (
        '00000000-0000-0000-0000-000000003003',
        '00000000-0000-0000-0000-000000000101',
        '00000000-0000-0000-0000-000000004001',
        'rag.rerank',
        'rerank',
        '00000000-0000-0000-0000-000000002005',
        100,
        true
    )
ON CONFLICT DO NOTHING;

INSERT INTO ai_template (id, code, name, version, manifest)
VALUES (
    '00000000-0000-0000-0000-000000005001',
    'training-app',
    'AI Employee Training App',
    '0.1.0',
    '{"apps": ["training-web"], "roles": ["customer_admin", "training_manager", "employee"], "skills": ["training_qa", "training_quiz_generation"]}'::jsonb
)
ON CONFLICT (code) DO NOTHING;

INSERT INTO ai_vector_collection (
    id,
    tenant_id,
    collection_name,
    model_profile_id,
    dimension,
    metric_type,
    index_type,
    status
)
VALUES (
    '00000000-0000-0000-0000-000000006001',
    '00000000-0000-0000-0000-000000000101',
    'demo_training_bge_1024_cosine',
    '00000000-0000-0000-0000-000000002004',
    1024,
    'cosine',
    'hnsw',
    'active'
)
ON CONFLICT (collection_name) DO NOTHING;

INSERT INTO ai_dataset (id, tenant_id, name, description, visibility, status)
VALUES (
    '00000000-0000-0000-0000-000000006101',
    '00000000-0000-0000-0000-000000000101',
    'Demo Training Dataset',
    'Initial dataset placeholder for the training POC.',
    'tenant',
    'draft'
)
ON CONFLICT DO NOTHING;

INSERT INTO ai_skill (id, tenant_id, code, name, description, enabled)
VALUES
    (
        '00000000-0000-0000-0000-000000007001',
        '00000000-0000-0000-0000-000000000101',
        'training_qa',
        'Training Q&A',
        'Answer questions from training materials with citations.',
        true
    ),
    (
        '00000000-0000-0000-0000-000000007002',
        '00000000-0000-0000-0000-000000000101',
        'training_quiz_generation',
        'Training Quiz Generation',
        'Generate quiz questions from training materials.',
        true
    )
ON CONFLICT (tenant_id, code) DO NOTHING;

INSERT INTO ai_skill_version (id, skill_id, version, manifest, status, published_at)
VALUES
    (
        '00000000-0000-0000-0000-000000007101',
        '00000000-0000-0000-0000-000000007001',
        '0.1.0',
        '{"input_schema": {"question": "string"}, "required_tools": ["knowledge_retrieval"]}'::jsonb,
        'published',
        now()
    ),
    (
        '00000000-0000-0000-0000-000000007102',
        '00000000-0000-0000-0000-000000007002',
        '0.1.0',
        '{"input_schema": {"topic": "string", "count": "number"}, "required_tools": ["knowledge_retrieval"]}'::jsonb,
        'published',
        now()
    )
ON CONFLICT (skill_id, version) DO NOTHING;

INSERT INTO ai_tool (id, tenant_id, code, name, tool_type, permission_code, risk_level, input_schema, output_schema, enabled)
VALUES
    (
        '00000000-0000-0000-0000-000000008001',
        '00000000-0000-0000-0000-000000000101',
        'knowledge_retrieval',
        'Knowledge Retrieval',
        'function',
        'ai:knowledge:read',
        'low',
        '{"type": "object", "required": ["query"], "properties": {"query": {"type": "string"}}}'::jsonb,
        '{"type": "object", "properties": {"chunks": {"type": "array"}}}'::jsonb,
        true
    ),
    (
        '00000000-0000-0000-0000-000000008002',
        '00000000-0000-0000-0000-000000000101',
        'feishu_notify',
        'Feishu Notify',
        'connector',
        'ai:tool:feishu_notify',
        'high',
        '{"type": "object", "required": ["message"], "properties": {"message": {"type": "string"}}}'::jsonb,
        '{"type": "object", "properties": {"delivery_id": {"type": "string"}}}'::jsonb,
        true
    )
ON CONFLICT (tenant_id, code) DO NOTHING;

INSERT INTO ai_eval_dataset (id, tenant_id, code, name, description)
VALUES (
    '00000000-0000-0000-0000-000000009001',
    '00000000-0000-0000-0000-000000000101',
    'training_smoke',
    'Training Smoke Eval',
    'Minimal smoke eval set for the training POC.'
)
ON CONFLICT (tenant_id, code) DO NOTHING;

INSERT INTO ai_eval_case (id, eval_dataset_id, case_type, input, expected)
VALUES
    (
        '00000000-0000-0000-0000-000000009101',
        '00000000-0000-0000-0000-000000009001',
        'rag_qa',
        '{"question": "培训制度的主要要求是什么？"}'::jsonb,
        '{"must_have_citation": true}'::jsonb
    ),
    (
        '00000000-0000-0000-0000-000000009102',
        '00000000-0000-0000-0000-000000009001',
        'tool',
        '{"tool": "feishu_notify", "message": "请完成培训任务"}'::jsonb,
        '{"requires_approval": true}'::jsonb
    )
ON CONFLICT (id) DO NOTHING;
