ALTER TABLE ai_app
    ADD COLUMN IF NOT EXISTS status TEXT NOT NULL DEFAULT 'active';

CREATE TABLE IF NOT EXISTS ai_app_dataset_binding (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES sys_tenant(id) ON DELETE CASCADE,
    app_id UUID NOT NULL REFERENCES ai_app(id) ON DELETE CASCADE,
    dataset_id UUID NOT NULL REFERENCES ai_dataset(id) ON DELETE CASCADE,
    binding_type TEXT NOT NULL DEFAULT 'default',
    required BOOLEAN NOT NULL DEFAULT true,
    sort_order INTEGER NOT NULL DEFAULT 0,
    created_by UUID,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (app_id, dataset_id, binding_type)
);

CREATE INDEX IF NOT EXISTS idx_ai_app_dataset_binding_tenant_app
    ON ai_app_dataset_binding (tenant_id, app_id, sort_order);

CREATE TABLE IF NOT EXISTS ai_app_visible_role (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES sys_tenant(id) ON DELETE CASCADE,
    app_id UUID NOT NULL REFERENCES ai_app(id) ON DELETE CASCADE,
    role_id UUID NOT NULL REFERENCES sys_tenant_role(id) ON DELETE CASCADE,
    created_by UUID,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (app_id, role_id)
);

CREATE INDEX IF NOT EXISTS idx_ai_app_visible_role_tenant_app
    ON ai_app_visible_role (tenant_id, app_id);

CREATE TABLE IF NOT EXISTS training_task (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES sys_tenant(id) ON DELETE CASCADE,
    app_id UUID REFERENCES ai_app(id) ON DELETE SET NULL,
    title TEXT NOT NULL,
    description TEXT,
    status TEXT NOT NULL DEFAULT 'draft',
    due_at TIMESTAMPTZ,
    owner_id UUID,
    visibility TEXT NOT NULL DEFAULT 'private',
    created_by UUID,
    published_at TIMESTAMPTZ,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_training_task_tenant_status
    ON training_task (tenant_id, status, updated_at DESC);

CREATE TABLE IF NOT EXISTS training_task_material (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES sys_tenant(id) ON DELETE CASCADE,
    task_id UUID NOT NULL REFERENCES training_task(id) ON DELETE CASCADE,
    dataset_id UUID NOT NULL REFERENCES ai_dataset(id) ON DELETE CASCADE,
    title TEXT,
    sort_order INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (task_id, dataset_id)
);

CREATE INDEX IF NOT EXISTS idx_training_task_material_task
    ON training_task_material (tenant_id, task_id, sort_order);

CREATE TABLE IF NOT EXISTS training_task_visible_role (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES sys_tenant(id) ON DELETE CASCADE,
    task_id UUID NOT NULL REFERENCES training_task(id) ON DELETE CASCADE,
    role_id UUID NOT NULL REFERENCES sys_tenant_role(id) ON DELETE CASCADE,
    created_by UUID,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (task_id, role_id)
);

CREATE INDEX IF NOT EXISTS idx_training_task_visible_role_task
    ON training_task_visible_role (tenant_id, task_id);

CREATE TABLE IF NOT EXISTS training_learning_progress (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES sys_tenant(id) ON DELETE CASCADE,
    task_id UUID NOT NULL REFERENCES training_task(id) ON DELETE CASCADE,
    user_id UUID NOT NULL,
    status TEXT NOT NULL DEFAULT 'not_started',
    progress_percent INTEGER NOT NULL DEFAULT 0,
    qa_count INTEGER NOT NULL DEFAULT 0,
    citation_click_count INTEGER NOT NULL DEFAULT 0,
    quiz_attempt_count INTEGER NOT NULL DEFAULT 0,
    started_at TIMESTAMPTZ,
    completed_at TIMESTAMPTZ,
    last_activity_at TIMESTAMPTZ,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (task_id, user_id)
);

CREATE INDEX IF NOT EXISTS idx_training_learning_progress_user
    ON training_learning_progress (tenant_id, user_id, updated_at DESC);

CREATE TABLE IF NOT EXISTS training_quiz (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES sys_tenant(id) ON DELETE CASCADE,
    task_id UUID NOT NULL REFERENCES training_task(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    description TEXT,
    status TEXT NOT NULL DEFAULT 'draft',
    passing_score DOUBLE PRECISION NOT NULL DEFAULT 80,
    max_attempts INTEGER NOT NULL DEFAULT 3,
    created_by UUID,
    published_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_training_quiz_task
    ON training_quiz (tenant_id, task_id);

CREATE TABLE IF NOT EXISTS training_quiz_question (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES sys_tenant(id) ON DELETE CASCADE,
    quiz_id UUID NOT NULL REFERENCES training_quiz(id) ON DELETE CASCADE,
    question_type TEXT NOT NULL,
    prompt TEXT NOT NULL,
    options JSONB NOT NULL DEFAULT '[]'::jsonb,
    correct_answer JSONB NOT NULL DEFAULT '[]'::jsonb,
    explanation TEXT,
    citation_refs JSONB NOT NULL DEFAULT '[]'::jsonb,
    weak_point TEXT,
    sort_order INTEGER NOT NULL DEFAULT 0,
    points DOUBLE PRECISION NOT NULL DEFAULT 1,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_training_quiz_question_quiz
    ON training_quiz_question (tenant_id, quiz_id, sort_order);

CREATE TABLE IF NOT EXISTS training_quiz_attempt (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES sys_tenant(id) ON DELETE CASCADE,
    task_id UUID NOT NULL REFERENCES training_task(id) ON DELETE CASCADE,
    quiz_id UUID NOT NULL REFERENCES training_quiz(id) ON DELETE CASCADE,
    user_id UUID NOT NULL,
    status TEXT NOT NULL DEFAULT 'in_progress',
    score DOUBLE PRECISION NOT NULL DEFAULT 0,
    max_score DOUBLE PRECISION NOT NULL DEFAULT 0,
    passed BOOLEAN NOT NULL DEFAULT false,
    started_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    submitted_at TIMESTAMPTZ,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_training_quiz_attempt_user
    ON training_quiz_attempt (tenant_id, user_id, created_at DESC);

CREATE TABLE IF NOT EXISTS training_quiz_answer (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES sys_tenant(id) ON DELETE CASCADE,
    attempt_id UUID NOT NULL REFERENCES training_quiz_attempt(id) ON DELETE CASCADE,
    question_id UUID NOT NULL REFERENCES training_quiz_question(id) ON DELETE CASCADE,
    answer JSONB NOT NULL DEFAULT '[]'::jsonb,
    correct BOOLEAN NOT NULL DEFAULT false,
    points_awarded DOUBLE PRECISION NOT NULL DEFAULT 0,
    feedback TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (attempt_id, question_id)
);

CREATE TABLE IF NOT EXISTS training_weak_point (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES sys_tenant(id) ON DELETE CASCADE,
    task_id UUID NOT NULL REFERENCES training_task(id) ON DELETE CASCADE,
    quiz_id UUID REFERENCES training_quiz(id) ON DELETE CASCADE,
    user_id UUID NOT NULL,
    weak_point TEXT NOT NULL,
    wrong_count INTEGER NOT NULL DEFAULT 0,
    last_attempt_id UUID REFERENCES training_quiz_attempt(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (task_id, user_id, weak_point)
);

CREATE INDEX IF NOT EXISTS idx_training_weak_point_tenant_user
    ON training_weak_point (tenant_id, user_id, wrong_count DESC);

CREATE TABLE IF NOT EXISTS training_notification_status (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES sys_tenant(id) ON DELETE CASCADE,
    task_id UUID NOT NULL REFERENCES training_task(id) ON DELETE CASCADE,
    user_id UUID NOT NULL,
    channel TEXT NOT NULL DEFAULT 'in_app',
    status TEXT NOT NULL DEFAULT 'pending',
    scheduled_at TIMESTAMPTZ,
    sent_at TIMESTAMPTZ,
    read_at TIMESTAMPTZ,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (task_id, user_id, channel)
);

CREATE INDEX IF NOT EXISTS idx_training_notification_status_user
    ON training_notification_status (tenant_id, user_id, updated_at DESC);

CREATE TABLE IF NOT EXISTS training_feedback (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES sys_tenant(id) ON DELETE CASCADE,
    task_id UUID REFERENCES training_task(id) ON DELETE SET NULL,
    user_id UUID NOT NULL,
    feedback_type TEXT NOT NULL,
    rag_run_id UUID REFERENCES ai_rag_run(id) ON DELETE SET NULL,
    quiz_attempt_id UUID REFERENCES training_quiz_attempt(id) ON DELETE SET NULL,
    payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    comment TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_training_feedback_tenant_task
    ON training_feedback (tenant_id, task_id, created_at DESC);

UPDATE ai_app
SET brand_config = jsonb_build_object(
        'name', 'Pivot Training',
        'primary_color', '#20625d',
        'accent_color', '#b66b2c',
        'logo_text', 'NT'
    ),
    default_config = jsonb_build_object(
        'entry_url', 'http://localhost:3002',
        'default_dataset_id', '00000000-0000-0000-0000-000000006101',
        'navigation', jsonb_build_array('tasks', 'ask', 'quiz', 'records', 'notifications')
    ),
    visibility = 'tenant',
    updated_at = now()
WHERE tenant_id = '00000000-0000-0000-0000-000000000101'
  AND code = 'training-demo';

INSERT INTO ai_app_dataset_binding (
    id,
    tenant_id,
    app_id,
    dataset_id,
    binding_type,
    required,
    sort_order,
    created_by
)
VALUES (
    '00000000-0000-0000-0000-000000014001',
    '00000000-0000-0000-0000-000000000101',
    '00000000-0000-0000-0000-000000004001',
    '00000000-0000-0000-0000-000000006101',
    'default',
    true,
    0,
    '00000000-0000-0000-0000-000000009001'
)
ON CONFLICT (app_id, dataset_id, binding_type) DO NOTHING;

INSERT INTO ai_app_visible_role (tenant_id, app_id, role_id, created_by)
SELECT
    '00000000-0000-0000-0000-000000000101'::uuid,
    '00000000-0000-0000-0000-000000004001'::uuid,
    role.id,
    '00000000-0000-0000-0000-000000009001'::uuid
FROM sys_tenant_role role
WHERE role.tenant_id = '00000000-0000-0000-0000-000000000101'
  AND role.code IN ('customer_admin', 'training_manager', 'employee')
ON CONFLICT (app_id, role_id) DO NOTHING;

INSERT INTO ai_app_release (
    id,
    app_id,
    version,
    status,
    config_snapshot,
    published_at,
    created_by
)
VALUES
    (
        '00000000-0000-0000-0000-000000014011',
        '00000000-0000-0000-0000-000000004001',
        '0.2.0-draft',
        'draft',
        jsonb_build_object(
            'app_type', 'training',
            'default_dataset_id', '00000000-0000-0000-0000-000000006101',
            'entry_url', 'http://localhost:3002'
        ),
        NULL,
        '00000000-0000-0000-0000-000000009001'
    ),
    (
        '00000000-0000-0000-0000-000000014012',
        '00000000-0000-0000-0000-000000004001',
        '0.2.0',
        'published',
        jsonb_build_object(
            'app_type', 'training',
            'default_dataset_id', '00000000-0000-0000-0000-000000006101',
            'entry_url', 'http://localhost:3002'
        ),
        now(),
        '00000000-0000-0000-0000-000000009001'
    )
ON CONFLICT (app_id, version) DO NOTHING;

INSERT INTO training_task (
    id,
    tenant_id,
    app_id,
    title,
    description,
    status,
    due_at,
    owner_id,
    visibility,
    created_by,
    published_at,
    metadata
)
VALUES (
    '00000000-0000-0000-0000-000000014101',
    '00000000-0000-0000-0000-000000000101',
    '00000000-0000-0000-0000-000000004001',
    'Security and HR Policy Basics',
    'Complete the required training, ask questions against the policy knowledge base, and pass the short quiz.',
    'published',
    now() + interval '14 days',
    '00000000-0000-0000-0000-000000009001',
    'private',
    '00000000-0000-0000-0000-000000009001',
    now(),
    '{"topic": "employee onboarding", "difficulty": "basic"}'::jsonb
)
ON CONFLICT DO NOTHING;

INSERT INTO training_task_material (
    id,
    tenant_id,
    task_id,
    dataset_id,
    title,
    sort_order
)
VALUES (
    '00000000-0000-0000-0000-000000014111',
    '00000000-0000-0000-0000-000000000101',
    '00000000-0000-0000-0000-000000014101',
    '00000000-0000-0000-0000-000000006101',
    'Demo Training Dataset',
    0
)
ON CONFLICT (task_id, dataset_id) DO NOTHING;

INSERT INTO training_task_visible_role (tenant_id, task_id, role_id, created_by)
SELECT
    '00000000-0000-0000-0000-000000000101'::uuid,
    '00000000-0000-0000-0000-000000014101'::uuid,
    role.id,
    '00000000-0000-0000-0000-000000009001'::uuid
FROM sys_tenant_role role
WHERE role.tenant_id = '00000000-0000-0000-0000-000000000101'
  AND role.code IN ('customer_admin', 'training_manager', 'employee')
ON CONFLICT (task_id, role_id) DO NOTHING;

INSERT INTO training_quiz (
    id,
    tenant_id,
    task_id,
    title,
    description,
    status,
    passing_score,
    max_attempts,
    created_by,
    published_at
)
VALUES (
    '00000000-0000-0000-0000-000000014201',
    '00000000-0000-0000-0000-000000000101',
    '00000000-0000-0000-0000-000000014101',
    'Policy Readiness Quiz',
    'Three-question smoke quiz for the training POC.',
    'published',
    66,
    3,
    '00000000-0000-0000-0000-000000009001',
    now()
)
ON CONFLICT DO NOTHING;

INSERT INTO training_quiz_question (
    id,
    tenant_id,
    quiz_id,
    question_type,
    prompt,
    options,
    correct_answer,
    explanation,
    citation_refs,
    weak_point,
    sort_order,
    points
)
VALUES
    (
        '00000000-0000-0000-0000-000000014211',
        '00000000-0000-0000-0000-000000000101',
        '00000000-0000-0000-0000-000000014201',
        'single_choice',
        'Which action is required before planned leave?',
        '[{"id":"a","text":"Tell a teammate only"},{"id":"b","text":"Submit the leave request for manager approval"},{"id":"c","text":"Skip the HR workflow"}]'::jsonb,
        '["b"]'::jsonb,
        'Planned leave must be submitted through the approval process so managers can review scheduling impact.',
        '[{"dataset_id":"00000000-0000-0000-0000-000000006101","label":"leave policy"}]'::jsonb,
        'leave policy',
        1,
        1
    ),
    (
        '00000000-0000-0000-0000-000000014212',
        '00000000-0000-0000-0000-000000000101',
        '00000000-0000-0000-0000-000000014201',
        'multiple_choice',
        'Which items belong in a reimbursement request?',
        '[{"id":"a","text":"Receipts"},{"id":"b","text":"Business purpose"},{"id":"c","text":"Personal notes unrelated to the expense"}]'::jsonb,
        '["a","b"]'::jsonb,
        'A complete reimbursement request includes receipts and business context for review.',
        '[{"dataset_id":"00000000-0000-0000-0000-000000006101","label":"finance policy"}]'::jsonb,
        'finance policy',
        2,
        1
    ),
    (
        '00000000-0000-0000-0000-000000014213',
        '00000000-0000-0000-0000-000000000101',
        '00000000-0000-0000-0000-000000014201',
        'true_false',
        'Passwords should be rotated every ninety days.',
        '[{"id":"true","text":"True"},{"id":"false","text":"False"}]'::jsonb,
        '["true"]'::jsonb,
        'The security training material requires password rotation on the ninety-day cadence.',
        '[{"dataset_id":"00000000-0000-0000-0000-000000006101","label":"security policy"}]'::jsonb,
        'security policy',
        3,
        1
    )
ON CONFLICT DO NOTHING;

INSERT INTO training_notification_status (
    id,
    tenant_id,
    task_id,
    user_id,
    channel,
    status,
    scheduled_at,
    sent_at,
    metadata
)
VALUES (
    '00000000-0000-0000-0000-000000014301',
    '00000000-0000-0000-0000-000000000101',
    '00000000-0000-0000-0000-000000014101',
    '00000000-0000-0000-0000-000000009002',
    'in_app',
    'sent',
    now(),
    now(),
    '{"message": "New required training is available."}'::jsonb
)
ON CONFLICT (task_id, user_id, channel) DO NOTHING;

UPDATE sys_tenant_role
SET permission_codes = array_append(permission_codes, 'ai:apps:manage')
WHERE tenant_id = '00000000-0000-0000-0000-000000000101'
  AND code = 'training_manager'
  AND NOT ('ai:apps:manage' = ANY(permission_codes));
