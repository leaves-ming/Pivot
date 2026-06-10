CREATE TABLE IF NOT EXISTS ai_delivery_apply (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    template_id UUID NOT NULL REFERENCES ai_template(id) ON DELETE CASCADE,
    tenant_id UUID NOT NULL REFERENCES sys_tenant(id) ON DELETE CASCADE,
    mode TEXT NOT NULL,
    status TEXT NOT NULL,
    plan JSONB NOT NULL DEFAULT '{}'::jsonb,
    result JSONB NOT NULL DEFAULT '{}'::jsonb,
    manual_steps JSONB NOT NULL DEFAULT '[]'::jsonb,
    applied_by UUID,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    finished_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_ai_delivery_apply_tenant_created
    ON ai_delivery_apply (tenant_id, created_at DESC);

CREATE TABLE IF NOT EXISTS ai_delivery_smoke_run (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    template_id UUID NOT NULL REFERENCES ai_template(id) ON DELETE CASCADE,
    tenant_id UUID NOT NULL REFERENCES sys_tenant(id) ON DELETE CASCADE,
    apply_id UUID REFERENCES ai_delivery_apply(id) ON DELETE SET NULL,
    status TEXT NOT NULL,
    checks JSONB NOT NULL DEFAULT '[]'::jsonb,
    summary JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_by UUID,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_ai_delivery_smoke_run_tenant_created
    ON ai_delivery_smoke_run (tenant_id, created_at DESC);

UPDATE sys_tenant_role
SET permission_codes = array(
    SELECT DISTINCT permission
    FROM unnest(permission_codes || ARRAY['ai:delivery:manage']) AS permissions(permission)
)
WHERE tenant_id = '00000000-0000-0000-0000-000000000101'
  AND code = 'customer_admin';

INSERT INTO ai_template (code, name, version, manifest)
VALUES
    (
        'llm-chat',
        'LLM Chat',
        '0.1.0',
        '{
            "schema_version": "delivery.template.v1",
            "category": "chat",
            "tenant": {"metadata": {"delivery_template": "llm-chat"}},
            "branding": {"product_name": "Pivot Chat", "accent": "#255f95"},
            "roles": [
                {"code": "customer_admin", "name": "Customer Admin", "permissions": ["ai:dashboard:view", "ai:apps:manage", "ai:models:manage", "ai:delivery:manage"]},
                {"code": "chat_user", "name": "Chat User", "permissions": ["ai:knowledge:read"]}
            ],
            "menus": ["chat.conversations", "chat.history"],
            "apps": [
                {"code": "llm-chat", "name": "LLM Chat", "type": "chat", "entry_url": "/chat", "visible_roles": ["customer_admin", "chat_user"]}
            ],
            "model_routes": [
                {"task": "rag.answer", "model_kind": "llm", "required": true}
            ],
            "prompts": [{"code": "chat.default", "version": "v1", "text": "Answer clearly and cite sources when context is present."}],
            "skills": [],
            "tools": [],
            "connectors": [],
            "plugins": [],
            "triggers": [],
            "eval_sets": [{"code": "chat_smoke", "name": "Chat Smoke Eval", "cases": [{"case_type": "intent", "input": {"input": "hello"}, "expected": {"intent": "chat"}}]}],
            "frontend": {"workspace": "apps/chat-web", "routes": ["/"]},
            "smoke_checks": ["roles_exist", "menus_configured", "permissions_configured", "model_routes_configured", "frontend_entry_available"],
            "manual_steps": ["Configure production LLM provider credentials before customer handoff."]
        }'::jsonb
    ),
    (
        'knowledge-base-chat',
        'Knowledge Base Chat',
        '0.1.0',
        '{
            "schema_version": "delivery.template.v1",
            "category": "knowledge",
            "tenant": {"metadata": {"delivery_template": "knowledge-base-chat"}},
            "branding": {"product_name": "Knowledge Assistant", "accent": "#1f7a4c"},
            "roles": [
                {"code": "customer_admin", "name": "Customer Admin", "permissions": ["ai:dashboard:view", "ai:apps:manage", "ai:knowledge:manage", "ai:evals:manage", "ai:delivery:manage"]},
                {"code": "knowledge_user", "name": "Knowledge User", "permissions": ["ai:knowledge:read"]}
            ],
            "menus": ["knowledge.ask", "knowledge.sources", "knowledge.feedback"],
            "apps": [
                {"code": "knowledge-chat", "name": "Knowledge Chat", "type": "knowledge", "entry_url": "/chat", "visible_roles": ["customer_admin", "knowledge_user"], "default_dataset": "default_knowledge"}
            ],
            "datasets": [{"code": "default_knowledge", "name": "Default Knowledge Base", "description": "Initial customer knowledge base.", "visibility": "private", "status": "draft"}],
            "model_routes": [
                {"task": "rag.answer", "model_kind": "llm", "required": true},
                {"task": "rag.embedding", "model_kind": "embedding", "required": true},
                {"task": "rag.rerank", "model_kind": "rerank", "required": false}
            ],
            "prompts": [{"code": "knowledge.answer", "version": "v1", "text": "Answer only from approved knowledge context and return citations."}],
            "skills": [{"code": "knowledge_qa", "name": "Knowledge QA", "description": "Grounded knowledge Q&A."}],
            "tools": [{"code": "knowledge_retrieval", "name": "Knowledge Retrieval", "tool_type": "function", "permission_code": "ai:knowledge:read", "risk_level": "low", "approval_policy": {"mode": "auto"}}],
            "connectors": [],
            "plugins": [],
            "triggers": [],
            "eval_sets": [{"code": "knowledge_smoke", "name": "Knowledge Smoke Eval", "cases": [{"case_type": "rag_qa", "input": {"question": "What is in the knowledge base?"}, "expected": {"must_have_citation": true}}]}],
            "frontend": {"workspace": "apps/chat-web", "routes": ["/"]},
            "smoke_checks": ["roles_exist", "menus_configured", "model_routes_configured", "dataset_exists", "knowledge_retrievable", "app_entry_available", "eval_cases_seeded"],
            "manual_steps": ["Upload customer source documents and run parser smoke before go-live."]
        }'::jsonb
    ),
    (
        'agent-workspace',
        'Agent Workspace',
        '0.1.0',
        '{
            "schema_version": "delivery.template.v1",
            "category": "agent",
            "tenant": {"metadata": {"delivery_template": "agent-workspace"}},
            "branding": {"product_name": "Agent Workspace", "accent": "#255f95"},
            "roles": [
                {"code": "customer_admin", "name": "Customer Admin", "permissions": ["ai:dashboard:view", "ai:agents:manage", "ai:tools:manage", "ai:runs:view", "ai:delivery:manage"]},
                {"code": "agent_operator", "name": "Agent Operator", "permissions": ["ai:agents:run", "ai:runs:view", "ai:tools:execute"]}
            ],
            "menus": ["agent.runs", "agent.approvals", "agent.traces"],
            "apps": [
                {"code": "agent-workspace", "name": "Agent Workspace", "type": "agent_workspace", "entry_url": "/agent", "visible_roles": ["customer_admin", "agent_operator"]}
            ],
            "model_routes": [{"task": "agent.react", "model_kind": "llm", "required": false}],
            "prompts": [{"code": "agent.system", "version": "v1", "text": "Plan, call approved tools, and keep a full trace."}],
            "skills": [],
            "tools": [{"code": "mock_echo", "name": "Mock Echo", "tool_type": "function", "permission_code": "ai:tools:execute", "risk_level": "low", "approval_policy": {"mode": "auto"}}],
            "connectors": [{"code": "github_connector", "provider": "github", "auth_type": "user_token"}],
            "plugins": [],
            "triggers": [],
            "eval_sets": [{"code": "agent_smoke", "name": "Agent Smoke Eval", "cases": [{"case_type": "react", "input": {"observed_steps": 2}, "expected": {"max_steps": 5, "task_success": true}}]}],
            "frontend": {"workspace": "apps/agent-workspace", "routes": ["/"]},
            "smoke_checks": ["roles_exist", "menus_configured", "tool_policy", "connector_configured", "app_entry_available", "eval_cases_seeded"],
            "manual_steps": ["Bind GitHub or customer connector credentials before enabling real repository reads."]
        }'::jsonb
    ),
    (
        'training-app',
        'AI Employee Training App',
        '0.2.0',
        '{
            "schema_version": "delivery.template.v1",
            "category": "training",
            "tenant": {"metadata": {"delivery_template": "training-app"}},
            "branding": {"product_name": "Employee Training", "accent": "#1f7a4c", "logo_text": "Pivot Training"},
            "roles": [
                {"code": "customer_admin", "name": "Customer Admin", "permissions": ["ai:dashboard:view", "ai:apps:manage", "ai:knowledge:manage", "ai:skills:manage", "ai:tools:manage", "ai:evals:manage", "ai:delivery:manage", "training:records:view"]},
                {"code": "training_manager", "name": "Training Manager", "permissions": ["training:records:view", "ai:apps:manage", "ai:knowledge:read"]},
                {"code": "instructor", "name": "Instructor", "permissions": ["ai:knowledge:read", "training:quiz:answer"]},
                {"code": "employee", "name": "Employee", "permissions": ["training:ask", "training:quiz:answer", "training:records:self", "ai:knowledge:read"]}
            ],
            "menus": ["training.tasks", "training.ask", "training.quiz", "training.records", "training.notifications"],
            "apps": [
                {"code": "training-demo", "name": "Employee Training", "type": "training", "entry_url": "/training", "visible_roles": ["customer_admin", "training_manager", "instructor", "employee"], "default_dataset": "training_default"}
            ],
            "datasets": [{"code": "training_default", "name": "Training Default Dataset", "description": "Default training knowledge base.", "visibility": "private", "status": "draft"}],
            "model_routes": [
                {"task": "rag.answer", "model_kind": "llm", "required": true},
                {"task": "rag.embedding", "model_kind": "embedding", "required": true},
                {"task": "rag.rerank", "model_kind": "rerank", "required": false}
            ],
            "prompts": [
                {"code": "training.answer", "version": "v1", "text": "Answer employee questions from training materials with citations."},
                {"code": "training.quiz", "version": "v1", "text": "Generate quiz questions with answers, explanations, and citations."}
            ],
            "skills": [
                {"code": "training_qa", "name": "Training QA", "description": "Grounded training question answering."},
                {"code": "training_quiz_generation", "name": "Training Quiz Generation", "description": "Generate cited quiz questions from training materials."}
            ],
            "tools": [
                {"code": "knowledge_retrieval", "name": "Knowledge Retrieval", "tool_type": "function", "permission_code": "ai:knowledge:read", "risk_level": "low", "approval_policy": {"mode": "auto"}},
                {"code": "feishu_notify", "name": "Feishu Notify", "tool_type": "connector", "permission_code": "ai:tool:feishu_notify", "risk_level": "high", "approval_policy": {"mode": "manual"}}
            ],
            "connectors": [{"code": "feishu_connector", "provider": "feishu", "auth_type": "app_credential"}],
            "plugins": [{"code": "training-reminder-plugin", "name": "Training Reminder Plugin", "version": "0.1.0"}],
            "triggers": [{"code": "webhook.training.reminder", "source_type": "webhook", "route_target": {"type": "job", "job_type": "training_reminder"}}],
            "eval_sets": [{"code": "training_smoke", "name": "Training Smoke Eval", "cases": [{"case_type": "intent", "input": {"input": "请基于培训资料生成测验"}, "expected": {"intent": "quiz_generation"}}, {"case_type": "tool", "input": {"tool": "feishu_notify", "tool_input": {"message": "请完成培训"}}, "expected": {"expected_tool": "feishu_notify", "requires_approval": true}}]}],
            "frontend": {"workspace": "apps/training-web", "routes": ["/", "/tasks", "/quiz", "/records"]},
            "smoke_checks": ["roles_exist", "menus_configured", "permissions_configured", "model_routes_configured", "dataset_exists", "knowledge_retrievable", "app_entry_available", "skill_enabled", "tool_policy", "connector_configured", "plugin_installed", "trigger_enabled", "eval_cases_seeded"],
            "manual_steps": ["Configure model and connector secrets.", "Upload customer training materials.", "Run eval-system-smoke before publishing."]
        }'::jsonb
    )
ON CONFLICT (code) DO UPDATE SET
    name = EXCLUDED.name,
    version = EXCLUDED.version,
    manifest = EXCLUDED.manifest,
    updated_at = now();
