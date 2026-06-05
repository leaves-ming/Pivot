CREATE TABLE IF NOT EXISTS ai_skill_enablement (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES sys_tenant(id) ON DELETE CASCADE,
    skill_id UUID NOT NULL REFERENCES ai_skill(id) ON DELETE CASCADE,
    enabled BOOLEAN NOT NULL DEFAULT true,
    config JSONB NOT NULL DEFAULT '{}'::jsonb,
    enabled_by UUID,
    enabled_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (tenant_id, skill_id)
);

CREATE INDEX IF NOT EXISTS idx_ai_skill_enablement_tenant
    ON ai_skill_enablement (tenant_id, enabled);

CREATE TABLE IF NOT EXISTS ai_skill_eval_case_binding (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES sys_tenant(id) ON DELETE CASCADE,
    skill_version_id UUID NOT NULL REFERENCES ai_skill_version(id) ON DELETE CASCADE,
    eval_case_id UUID NOT NULL REFERENCES ai_eval_case(id) ON DELETE CASCADE,
    enabled BOOLEAN NOT NULL DEFAULT true,
    expectation JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_by UUID,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (skill_version_id, eval_case_id)
);

CREATE INDEX IF NOT EXISTS idx_ai_skill_eval_case_binding_tenant
    ON ai_skill_eval_case_binding (tenant_id, skill_version_id);

CREATE TABLE IF NOT EXISTS ai_skill_run (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES sys_tenant(id) ON DELETE CASCADE,
    skill_id UUID NOT NULL REFERENCES ai_skill(id) ON DELETE CASCADE,
    skill_version_id UUID REFERENCES ai_skill_version(id) ON DELETE SET NULL,
    app_id UUID REFERENCES ai_app(id) ON DELETE SET NULL,
    task_id UUID REFERENCES training_task(id) ON DELETE SET NULL,
    run_id UUID REFERENCES ai_run(id) ON DELETE SET NULL,
    status TEXT NOT NULL DEFAULT 'running',
    input JSONB NOT NULL DEFAULT '{}'::jsonb,
    output JSONB NOT NULL DEFAULT '{}'::jsonb,
    error_message TEXT,
    latency_ms INTEGER,
    created_by UUID,
    started_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    finished_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_ai_skill_run_tenant_created
    ON ai_skill_run (tenant_id, created_at DESC);

UPDATE ai_skill_version version
SET manifest = jsonb_build_object(
        'schema_version', 'skill.v1',
        'id', 'training_qa',
        'name', 'Training Q&A',
        'description', 'Answer questions from training materials with citations.',
        'input_schema', jsonb_build_object(
            'type', 'object',
            'required', jsonb_build_array('question'),
            'properties', jsonb_build_object(
                'question', jsonb_build_object('type', 'string'),
                'dataset_ids', jsonb_build_object('type', 'array', 'items', jsonb_build_object('type', 'string'))
            )
        ),
        'output_schema', jsonb_build_object(
            'type', 'object',
            'required', jsonb_build_array('answer', 'citations'),
            'properties', jsonb_build_object(
                'answer', jsonb_build_object('type', 'string'),
                'citations', jsonb_build_object('type', 'array')
            )
        ),
        'required_tools', jsonb_build_array('knowledge_retrieval'),
        'required_model_routes', jsonb_build_array('rag.answer', 'rag.embedding', 'rag.rerank'),
        'prompt_version', 'training-qa-v1'
    )
FROM ai_skill skill
WHERE version.skill_id = skill.id
  AND skill.tenant_id = '00000000-0000-0000-0000-000000000101'
  AND skill.code = 'training_qa'
  AND version.version = '0.1.0';

UPDATE ai_skill_version version
SET manifest = jsonb_build_object(
        'schema_version', 'skill.v1',
        'id', 'training_quiz_generation',
        'name', 'Training Quiz Generation',
        'description', 'Generate quiz questions from task-bound training materials.',
        'input_schema', jsonb_build_object(
            'type', 'object',
            'required', jsonb_build_array('task_id', 'topic', 'count'),
            'properties', jsonb_build_object(
                'task_id', jsonb_build_object('type', 'string'),
                'topic', jsonb_build_object('type', 'string'),
                'difficulty', jsonb_build_object('type', 'string', 'enum', jsonb_build_array('basic', 'intermediate', 'advanced')),
                'count', jsonb_build_object('type', 'integer', 'minimum', 1, 'maximum', 10),
                'question_types', jsonb_build_object(
                    'type', 'array',
                    'items', jsonb_build_object('type', 'string', 'enum', jsonb_build_array('single_choice', 'multiple_choice', 'true_false'))
                )
            )
        ),
        'output_schema', jsonb_build_object(
            'type', 'object',
            'required', jsonb_build_array('quiz_id', 'questions'),
            'properties', jsonb_build_object(
                'quiz_id', jsonb_build_object('type', 'string'),
                'questions', jsonb_build_object('type', 'array'),
                'citations', jsonb_build_object('type', 'array')
            )
        ),
        'required_tools', jsonb_build_array('knowledge_retrieval'),
        'required_model_routes', jsonb_build_array('rag.answer', 'rag.embedding', 'rag.rerank'),
        'prompt_version', 'training-quiz-generation-v1'
    )
FROM ai_skill skill
WHERE version.skill_id = skill.id
  AND skill.tenant_id = '00000000-0000-0000-0000-000000000101'
  AND skill.code = 'training_quiz_generation'
  AND version.version = '0.1.0';

INSERT INTO ai_skill_enablement (
    id,
    tenant_id,
    skill_id,
    enabled,
    config,
    enabled_by,
    enabled_at
)
SELECT
    CASE
        WHEN skill.code = 'training_qa' THEN '00000000-0000-0000-0000-000000015001'::uuid
        ELSE '00000000-0000-0000-0000-000000015002'::uuid
    END,
    skill.tenant_id,
    skill.id,
    true,
    '{}'::jsonb,
    '00000000-0000-0000-0000-000000009001'::uuid,
    now()
FROM ai_skill skill
WHERE skill.tenant_id = '00000000-0000-0000-0000-000000000101'
  AND skill.code IN ('training_qa', 'training_quiz_generation')
ON CONFLICT (tenant_id, skill_id)
DO UPDATE SET
    enabled = EXCLUDED.enabled,
    config = EXCLUDED.config,
    enabled_by = EXCLUDED.enabled_by,
    enabled_at = EXCLUDED.enabled_at,
    updated_at = now();

INSERT INTO ai_skill_eval_case_binding (
    id,
    tenant_id,
    skill_version_id,
    eval_case_id,
    enabled,
    expectation,
    created_by
)
SELECT
    '00000000-0000-0000-0000-000000015101'::uuid,
    skill.tenant_id,
    version.id,
    eval_case.id,
    true,
    '{"must_generate_questions": true, "count": 5}'::jsonb,
    '00000000-0000-0000-0000-000000009001'::uuid
FROM ai_skill skill
JOIN ai_skill_version version ON version.skill_id = skill.id
JOIN ai_eval_dataset eval_dataset
    ON eval_dataset.tenant_id = skill.tenant_id
   AND eval_dataset.code = 'training_smoke'
JOIN ai_eval_case eval_case
    ON eval_case.eval_dataset_id = eval_dataset.id
   AND eval_case.case_type = 'tool'
WHERE skill.tenant_id = '00000000-0000-0000-0000-000000000101'
  AND skill.code = 'training_quiz_generation'
  AND version.version = '0.1.0'
ORDER BY eval_case.created_at ASC
LIMIT 1
ON CONFLICT (skill_version_id, eval_case_id) DO NOTHING;

UPDATE sys_tenant_role
SET permission_codes = array_append(permission_codes, 'ai:skills:manage')
WHERE tenant_id = '00000000-0000-0000-0000-000000000101'
  AND code IN ('customer_admin', 'training_manager')
  AND NOT ('ai:skills:manage' = ANY(permission_codes));
