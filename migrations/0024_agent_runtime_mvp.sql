CREATE TABLE IF NOT EXISTS ai_agent (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES sys_tenant(id) ON DELETE CASCADE,
    code TEXT NOT NULL,
    name TEXT NOT NULL,
    description TEXT,
    system_prompt TEXT NOT NULL,
    enabled BOOLEAN NOT NULL DEFAULT true,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (tenant_id, code)
);

CREATE TABLE IF NOT EXISTS ai_agent_prompt_version (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    agent_id UUID NOT NULL REFERENCES ai_agent(id) ON DELETE CASCADE,
    version INTEGER NOT NULL,
    system_prompt TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'draft',
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    published_at TIMESTAMPTZ,
    UNIQUE (agent_id, version)
);

CREATE TABLE IF NOT EXISTS ai_agent_tool_binding (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    agent_id UUID NOT NULL REFERENCES ai_agent(id) ON DELETE CASCADE,
    tool_id UUID NOT NULL REFERENCES ai_tool(id) ON DELETE CASCADE,
    policy JSONB NOT NULL DEFAULT '{}'::jsonb,
    enabled BOOLEAN NOT NULL DEFAULT true,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (agent_id, tool_id)
);

CREATE TABLE IF NOT EXISTS ai_agent_skill_binding (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    agent_id UUID NOT NULL REFERENCES ai_agent(id) ON DELETE CASCADE,
    skill_id UUID,
    skill_code TEXT,
    policy JSONB NOT NULL DEFAULT '{}'::jsonb,
    enabled BOOLEAN NOT NULL DEFAULT true,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (agent_id, skill_code)
);

CREATE TABLE IF NOT EXISTS ai_agent_memory_policy (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    agent_id UUID NOT NULL REFERENCES ai_agent(id) ON DELETE CASCADE,
    policy JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (agent_id)
);

CREATE TABLE IF NOT EXISTS ai_agent_budget_policy (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    agent_id UUID NOT NULL REFERENCES ai_agent(id) ON DELETE CASCADE,
    policy JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (agent_id)
);

CREATE TABLE IF NOT EXISTS ai_agent_model_route_policy (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    agent_id UUID NOT NULL REFERENCES ai_agent(id) ON DELETE CASCADE,
    policy JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (agent_id)
);

CREATE TABLE IF NOT EXISTS ai_agent_run (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES sys_tenant(id) ON DELETE CASCADE,
    agent_id UUID NOT NULL REFERENCES ai_agent(id) ON DELETE CASCADE,
    run_id UUID NOT NULL REFERENCES ai_run(id) ON DELETE CASCADE,
    status TEXT NOT NULL,
    intent TEXT NOT NULL,
    input JSONB NOT NULL DEFAULT '{}'::jsonb,
    output JSONB NOT NULL DEFAULT '{}'::jsonb,
    current_step INTEGER NOT NULL DEFAULT 0,
    final_answer TEXT,
    pending_action JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    finished_at TIMESTAMPTZ,
    UNIQUE (run_id)
);

CREATE TABLE IF NOT EXISTS ai_agent_trace (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES sys_tenant(id) ON DELETE CASCADE,
    agent_run_id UUID NOT NULL REFERENCES ai_agent_run(id) ON DELETE CASCADE,
    run_id UUID NOT NULL REFERENCES ai_run(id) ON DELETE CASCADE,
    step_id UUID REFERENCES ai_run_step(id) ON DELETE SET NULL,
    sequence_no BIGINT NOT NULL,
    event_type TEXT NOT NULL,
    payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (agent_run_id, sequence_no)
);

CREATE INDEX IF NOT EXISTS idx_ai_agent_tenant_enabled
    ON ai_agent (tenant_id, enabled, updated_at DESC);

CREATE INDEX IF NOT EXISTS idx_ai_agent_run_tenant_status
    ON ai_agent_run (tenant_id, status, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_ai_agent_trace_run_seq
    ON ai_agent_trace (agent_run_id, sequence_no);

INSERT INTO ai_agent (
    id,
    tenant_id,
    code,
    name,
    description,
    system_prompt,
    enabled,
    metadata
)
VALUES (
    '00000000-0000-0000-0000-000000024001',
    '00000000-0000-0000-0000-000000000101',
    'training_agent',
    'Training Agent',
    'Agent runtime MVP for training knowledge, code search, and approval-gated notifications.',
    'You are a Pivot training agent. Route intents, use bound tools, and write every action to Run Graph.',
    true,
    '{"runtime": "m4_mvp", "react": "rule_based"}'::jsonb
)
ON CONFLICT (tenant_id, code)
DO UPDATE SET
    name = EXCLUDED.name,
    description = EXCLUDED.description,
    system_prompt = EXCLUDED.system_prompt,
    enabled = EXCLUDED.enabled,
    metadata = EXCLUDED.metadata,
    updated_at = now();

INSERT INTO ai_agent_prompt_version (
    id,
    agent_id,
    version,
    system_prompt,
    status,
    published_at
)
VALUES (
    '00000000-0000-0000-0000-000000024011',
    '00000000-0000-0000-0000-000000024001',
    1,
    'You are a Pivot training agent. Route intents, use bound tools, and write every action to Run Graph.',
    'published',
    now()
)
ON CONFLICT (agent_id, version)
DO UPDATE SET
    system_prompt = EXCLUDED.system_prompt,
    status = EXCLUDED.status,
    published_at = EXCLUDED.published_at;

INSERT INTO ai_agent_memory_policy (
    agent_id,
    policy
)
VALUES (
    '00000000-0000-0000-0000-000000024001',
    '{"mode": "none", "mvp": true}'::jsonb
)
ON CONFLICT (agent_id)
DO UPDATE SET policy = EXCLUDED.policy, updated_at = now();

INSERT INTO ai_agent_budget_policy (
    agent_id,
    policy
)
VALUES (
    '00000000-0000-0000-0000-000000024001',
    '{"max_steps": 8, "max_tool_calls": 3, "max_cost_cents": 100, "max_latency_ms": 30000}'::jsonb
)
ON CONFLICT (agent_id)
DO UPDATE SET policy = EXCLUDED.policy, updated_at = now();

INSERT INTO ai_agent_model_route_policy (
    agent_id,
    policy
)
VALUES (
    '00000000-0000-0000-0000-000000024001',
    '{"planner": "agent.planner", "answer": "agent.answer", "model_boundary": "pivot-model"}'::jsonb
)
ON CONFLICT (agent_id)
DO UPDATE SET policy = EXCLUDED.policy, updated_at = now();

INSERT INTO ai_model_route (
    id,
    tenant_id,
    app_id,
    skill_id,
    task,
    model_kind,
    model_profile_id,
    priority,
    enabled,
    policy
)
VALUES
    (
        '00000000-0000-0000-0000-000000024021',
        '00000000-0000-0000-0000-000000000101',
        NULL,
        NULL,
        'agent.planner',
        'llm',
        '00000000-0000-0000-0000-000000002003',
        100,
        true,
        '{"runtime": "m4_mvp"}'::jsonb
    ),
    (
        '00000000-0000-0000-0000-000000024022',
        '00000000-0000-0000-0000-000000000101',
        NULL,
        NULL,
        'agent.answer',
        'llm',
        '00000000-0000-0000-0000-000000002003',
        100,
        true,
        '{"runtime": "m4_mvp"}'::jsonb
    )
ON CONFLICT DO NOTHING;

INSERT INTO ai_agent_skill_binding (
    agent_id,
    skill_code,
    policy,
    enabled
)
VALUES (
    '00000000-0000-0000-0000-000000024001',
    'training_quiz_generation',
    '{"intent": "quiz_generation"}'::jsonb,
    true
)
ON CONFLICT (agent_id, skill_code)
DO UPDATE SET policy = EXCLUDED.policy, enabled = EXCLUDED.enabled;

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
        CASE
            WHEN tool.code = 'knowledge_retrieval' THEN 'rag'
            WHEN tool.code = 'github_repo_search' THEN 'code_search'
            WHEN tool.code = 'feishu_notify' THEN 'tool_call'
            WHEN tool.code = 'media_generate_image' THEN 'tool_call'
            WHEN tool.code = 'mcp_registry_search' THEN 'tool_call'
            ELSE 'tool_call'
        END,
        'max_retries',
        1
    ),
    true
FROM ai_tool tool
WHERE tool.tenant_id = '00000000-0000-0000-0000-000000000101'
  AND tool.code IN (
      'knowledge_retrieval',
      'github_repo_search',
      'feishu_notify',
      'media_generate_image',
      'mcp_registry_search'
  )
ON CONFLICT (agent_id, tool_id)
DO UPDATE SET policy = EXCLUDED.policy, enabled = EXCLUDED.enabled;

UPDATE sys_tenant_role
SET permission_codes = array_append(permission_codes, 'ai:agents:manage')
WHERE tenant_id = '00000000-0000-0000-0000-000000000101'
  AND code IN ('customer_admin', 'training_manager')
  AND NOT ('ai:agents:manage' = ANY(permission_codes));

UPDATE sys_tenant_role
SET permission_codes = array_append(permission_codes, 'ai:agents:run')
WHERE tenant_id = '00000000-0000-0000-0000-000000000101'
  AND code IN ('customer_admin', 'training_manager', 'employee')
  AND NOT ('ai:agents:run' = ANY(permission_codes));

UPDATE sys_tenant_role
SET permission_codes = array_append(permission_codes, 'ai:tool:github_repo_search')
WHERE tenant_id = '00000000-0000-0000-0000-000000000101'
  AND code IN ('customer_admin', 'training_manager')
  AND NOT ('ai:tool:github_repo_search' = ANY(permission_codes));

UPDATE sys_tenant_role
SET permission_codes = array_append(permission_codes, 'ai:knowledge:read')
WHERE tenant_id = '00000000-0000-0000-0000-000000000101'
  AND code = 'employee'
  AND NOT ('ai:knowledge:read' = ANY(permission_codes));

INSERT INTO ai_eval_case (
    id,
    eval_dataset_id,
    case_type,
    input,
    expected,
    metadata
)
VALUES
    (
        '00000000-0000-0000-0000-000000024101',
        '00000000-0000-0000-0000-000000009001',
        'intent',
        '{"text": "hello, summarize the training app status"}'::jsonb,
        '{"intent": "chat"}'::jsonb,
        '{"source": "m4_agent_runtime"}'::jsonb
    ),
    (
        '00000000-0000-0000-0000-000000024102',
        '00000000-0000-0000-0000-000000009001',
        'intent',
        '{"text": "根据培训资料查找请假政策"}'::jsonb,
        '{"intent": "rag"}'::jsonb,
        '{"source": "m4_agent_runtime"}'::jsonb
    ),
    (
        '00000000-0000-0000-0000-000000024103',
        '00000000-0000-0000-0000-000000009001',
        'intent',
        '{"text": "send this Feishu reminder", "tool_code": "feishu_notify"}'::jsonb,
        '{"intent": "tool_call", "requires_approval": true}'::jsonb,
        '{"source": "m4_agent_runtime"}'::jsonb
    ),
    (
        '00000000-0000-0000-0000-000000024104',
        '00000000-0000-0000-0000-000000009001',
        'intent',
        '{"text": "基于资料生成 5 道测验题"}'::jsonb,
        '{"intent": "quiz_generation"}'::jsonb,
        '{"source": "m4_agent_runtime"}'::jsonb
    ),
    (
        '00000000-0000-0000-0000-000000024105',
        '00000000-0000-0000-0000-000000009001',
        'intent',
        '{"text": "search the GitHub repo for auth code"}'::jsonb,
        '{"intent": "code_search"}'::jsonb,
        '{"source": "m4_agent_runtime"}'::jsonb
    ),
    (
        '00000000-0000-0000-0000-000000024106',
        '00000000-0000-0000-0000-000000009001',
        'intent',
        '{"text": "这个问题需要转人工处理"}'::jsonb,
        '{"intent": "human_handoff", "pauses": true}'::jsonb,
        '{"source": "m4_agent_runtime"}'::jsonb
    )
ON CONFLICT (id) DO NOTHING;
