export type ModuleId =
  | "apps"
  | "skills"
  | "models"
  | "knowledge"
  | "agents"
  | "tools"
  | "mcp"
  | "media"
  | "connectors"
  | "plugins"
  | "triggers"
  | "evals"
  | "traces"
  | "delivery"
  | "production";

export type ModuleStatus = "Ready" | "Wired" | "Draft";

export type AdminModule = {
  id: ModuleId;
  label: string;
  path: string;
  category: "AI Core" | "Runtime" | "Governance";
  status: ModuleStatus;
  health: string;
  permission: string;
  endpoint: string;
  owner: string;
  metrics: Array<{ label: string; value: string; tone: "neutral" | "good" | "warn" }>;
  records: Array<{ name: string; state: string; detail: string }>;
};

export const modules: AdminModule[] = [
  {
    id: "apps",
    label: "Apps",
    path: "/apps",
    category: "AI Core",
    status: "Wired",
    health: "Training MVP",
    permission: "ai:apps:manage",
    endpoint: "GET /api/admin/apps",
    owner: "training-web",
    metrics: [
      { label: "Types", value: "4", tone: "neutral" },
      { label: "Release", value: "on", tone: "good" },
      { label: "Tasks", value: "MVP", tone: "good" }
    ],
    records: [
      { name: "training-demo", state: "published", detail: "customer entry app" },
      { name: "default dataset", state: "bound", detail: "Demo Training Dataset" },
      { name: "visible roles", state: "seeded", detail: "employee / manager / admin" }
    ]
  },
  {
    id: "skills",
    label: "Skills",
    path: "/skills",
    category: "AI Core",
    status: "Wired",
    health: "Manifest MVP",
    permission: "ai:skills:manage",
    endpoint: "GET /api/admin/skills",
    owner: "pivot-skill",
    metrics: [
      { label: "Manifest", value: "v1", tone: "good" },
      { label: "Enablement", value: "tenant", tone: "good" },
      { label: "Runs", value: "trace", tone: "neutral" }
    ],
    records: [
      { name: "training_quiz_generation", state: "enabled", detail: "generates quiz questions" },
      { name: "required tools", state: "checked", detail: "knowledge_retrieval" },
      { name: "model routes", state: "checked", detail: "rag.answer / embedding / rerank" }
    ]
  },
  {
    id: "models",
    label: "Models",
    path: "/models",
    category: "AI Core",
    status: "Wired",
    health: "DB route mock",
    permission: "ai:models:manage",
    endpoint: "POST /api/admin/models/mock-call",
    owner: "pivot-model",
    metrics: [
      { label: "Providers", value: "1", tone: "neutral" },
      { label: "Routes", value: "3", tone: "good" },
      { label: "Usage hook", value: "On", tone: "good" }
    ],
    records: [
      { name: "rag.answer", state: "active", detail: "demo-chat-model" },
      { name: "rag.embedding", state: "active", detail: "demo-embedding-model" },
      { name: "rag.rerank", state: "active", detail: "demo-rerank-model" }
    ]
  },
  {
    id: "knowledge",
    label: "Knowledge",
    path: "/knowledge",
    category: "AI Core",
    status: "Wired",
    health: "Asset smoke",
    permission: "ai:knowledge:manage",
    endpoint: "POST /api/admin/assets/mock",
    owner: "pivot-rag",
    metrics: [
      { label: "Datasets", value: "2+", tone: "good" },
      { label: "Vector dims", value: "1024", tone: "neutral" },
      { label: "Parser", value: "mock", tone: "warn" }
    ],
    records: [
      { name: "Demo Training Dataset", state: "draft", detail: "seeded POC dataset" },
      { name: "M0.11 Mock Dataset", state: "active", detail: "asset flow dataset" },
      { name: "m0_11_assets_bge_1024_cosine", state: "active", detail: "vector collection" }
    ]
  },
  {
    id: "agents",
    label: "Agents",
    path: "/agents",
    category: "Runtime",
    status: "Wired",
    health: "Runtime MVP",
    permission: "ai:agents:manage",
    endpoint: "POST /api/admin/agents/runs",
    owner: "pivot-agent",
    metrics: [
      { label: "Intent", value: "rules", tone: "good" },
      { label: "ReAct", value: "MVP", tone: "good" },
      { label: "Approval", value: "resume", tone: "good" }
    ],
    records: [
      { name: "training_agent", state: "enabled", detail: "RAG, code search, tool call" },
      { name: "Run Graph", state: "wired", detail: "intent / tool / observation / final answer" },
      { name: "High risk tool", state: "paused", detail: "approval request and resume token" }
    ]
  },
  {
    id: "tools",
    label: "Tools",
    path: "/tools",
    category: "Runtime",
    status: "Wired",
    health: "Registry CRUD",
    permission: "ai:tools:manage",
    endpoint: "GET /api/admin/tools",
    owner: "pivot-tools",
    metrics: [
      { label: "CRUD", value: "on", tone: "good" },
      { label: "Approval", value: "policy", tone: "neutral" },
      { label: "Audit", value: "calls", tone: "good" }
    ],
    records: [
      { name: "knowledge_retrieval", state: "enabled", detail: "seeded tool" },
      { name: "mock_echo", state: "enabled", detail: "mock function executor" },
      { name: "feishu_notify", state: "high risk", detail: "manual approval policy" }
    ]
  },
  {
    id: "mcp",
    label: "MCP",
    path: "/mcp",
    category: "Runtime",
    status: "Wired",
    health: "Gateway POC",
    permission: "ai:mcp:manage",
    endpoint: "POST /api/admin/mcp/tools/{mcp_tool_id}/call",
    owner: "pivot-mcp",
    metrics: [
      { label: "Discovery", value: "mock", tone: "good" },
      { label: "Registry", value: "tool", tone: "good" },
      { label: "Proxy", value: "audit", tone: "neutral" }
    ],
    records: [
      { name: "Demo MCP Server", state: "enabled", detail: "server registry" },
      { name: "registry.search", state: "discovered", detail: "MCP tool" },
      { name: "mcp_registry_search", state: "tool", detail: "Tool Registry exposed" }
    ]
  },
  {
    id: "media",
    label: "Media",
    path: "/media",
    category: "Runtime",
    status: "Wired",
    health: "Image tool",
    permission: "ai:tool:media_generate",
    endpoint: "POST /api/admin/media/generate-image",
    owner: "pivot-tools",
    metrics: [
      { label: "Job", value: "async", tone: "good" },
      { label: "Asset", value: "preview", tone: "good" },
      { label: "Provider", value: "mock", tone: "neutral" }
    ],
    records: [
      { name: "media_generate_image", state: "enabled", detail: "medium risk media tool" },
      { name: "media.image.generate", state: "routed", detail: "demo-image-model" },
      { name: "ai_media_asset", state: "stored", detail: "preview URL available" }
    ]
  },
  {
    id: "connectors",
    label: "Connectors",
    path: "/connectors",
    category: "Runtime",
    status: "Wired",
    health: "GitHub read POC",
    permission: "ai:connectors:github",
    endpoint: "GET /api/admin/connectors/github/repos",
    owner: "pivot-connectors",
    metrics: [
      { label: "Provider", value: "GitHub", tone: "neutral" },
      { label: "Auth", value: "bound", tone: "good" },
      { label: "Read", value: "repo", tone: "good" }
    ],
    records: [
      { name: "github_connector", state: "enabled", detail: "user token or GitHub App" },
      { name: "repo search/read", state: "tool", detail: "Tool Registry exposed" },
      { name: "write operations", state: "high risk", detail: "approval placeholder" }
    ]
  },
  {
    id: "plugins",
    label: "Plugins",
    path: "/plugins",
    category: "Runtime",
    status: "Wired",
    health: "Manifest install",
    permission: "ai:plugins:manage",
    endpoint: "POST /api/admin/plugins/install-local",
    owner: "pivot-plugin",
    metrics: [
      { label: "Schema", value: "plugin.v1", tone: "neutral" },
      { label: "Install", value: "on", tone: "good" },
      { label: "Capability", value: "tool", tone: "good" }
    ],
    records: [
      { name: "training-reminder-plugin", state: "installed", detail: "tenant scope" },
      { name: "feishu_notify", state: "discovered", detail: "capability ref" },
      { name: "permissions", state: "reviewed", detail: "ai:tool:feishu_notify" }
    ]
  },
  {
    id: "triggers",
    label: "Triggers",
    path: "/triggers",
    category: "Runtime",
    status: "Wired",
    health: "Webhook signed",
    permission: "ai:triggers:manage",
    endpoint: "POST /api/triggers/{trigger_id}/webhook",
    owner: "pivot-trigger",
    metrics: [
      { label: "Target", value: "job", tone: "neutral" },
      { label: "Signature", value: "HMAC", tone: "good" },
      { label: "Idempotency", value: "on", tone: "good" }
    ],
    records: [
      { name: "webhook.training.reminder", state: "enabled", detail: "signed webhook" },
      { name: "route target", state: "job", detail: "sys_job queued" },
      { name: "idempotency", state: "enabled", detail: "header or payload key" }
    ]
  },
  {
    id: "evals",
    label: "Evals",
    path: "/evals",
    category: "Governance",
    status: "Wired",
    health: "Runner MVP",
    permission: "ai:evals:manage",
    endpoint: "POST /api/admin/evals/runs",
    owner: "pivot-eval",
    metrics: [
      { label: "Cases", value: "20+", tone: "good" },
      { label: "Types", value: "7", tone: "good" },
      { label: "Gate", value: "smoke", tone: "neutral" }
    ],
    records: [
      { name: "training_smoke", state: "seeded", detail: "RAG, intent, tool, ReAct, security" },
      { name: "feedback import", state: "enabled", detail: "training feedback to eval case" },
      { name: "eval-system-smoke", state: "script", detail: "M5 CI smoke runner" }
    ]
  },
  {
    id: "traces",
    label: "Traces",
    path: "/traces",
    category: "Governance",
    status: "Ready",
    health: "Audit DB",
    permission: "ai:runs:view",
    endpoint: "GET /api/admin/runs/{run_id}/graph",
    owner: "pivot-ai-core",
    metrics: [
      { label: "Trace id", value: "on", tone: "good" },
      { label: "Audit", value: "on", tone: "good" },
      { label: "Events", value: "ordered", tone: "good" }
    ],
    records: [
      { name: "ai.run_graph.mock", state: "audited", detail: "run resource" },
      { name: "ai.model.mock_call", state: "audited", detail: "model profile" },
      { name: "sys.job.mock", state: "audited", detail: "job resource" }
    ]
  },
  {
    id: "delivery",
    label: "Delivery",
    path: "/delivery",
    category: "Governance",
    status: "Wired",
    health: "Template MVP",
    permission: "ai:delivery:manage",
    endpoint: "POST /api/admin/delivery/templates/{template_id}/apply",
    owner: "pivot-delivery",
    metrics: [
      { label: "Templates", value: "4", tone: "good" },
      { label: "Apply", value: "idempotent", tone: "good" },
      { label: "Smoke", value: "runner", tone: "neutral" }
    ],
    records: [
      { name: "training-app", state: "default", detail: "roles, app, skill, tool, eval" },
      { name: "dry-run", state: "enabled", detail: "plan without writes" },
      { name: "smoke runner", state: "enabled", detail: "menus, routes, tools, eval" }
    ]
  },
  {
    id: "production",
    label: "Production",
    path: "/production",
    category: "Governance",
    status: "Wired",
    health: "Readiness",
    permission: "ai:delivery:manage",
    endpoint: "GET /api/admin/production/readiness",
    owner: "pivot-backend",
    metrics: [
      { label: "Readiness", value: "API", tone: "good" },
      { label: "Soak", value: "tracked", tone: "neutral" },
      { label: "Rollout", value: "guarded", tone: "good" }
    ],
    records: [
      { name: "ai_production_soak_run", state: "linked", detail: "readiness evidence" },
      { name: "ai_rollout_policy", state: "linked", detail: "gray release guardrails" },
      { name: "config export", state: "enabled", detail: "production handoff snapshot" }
    ]
  }
];

export const dashboardStats = [
  { label: "Foundation modules", value: "15", tone: "neutral" },
  { label: "DB smoke APIs", value: "12", tone: "good" },
  { label: "M0 phase", value: "13/13", tone: "good" },
  { label: "Audit coverage", value: "Admin", tone: "good" }
] as const;

export const permissionMenu = [
  "ai:dashboard:view",
  "ai:apps:manage",
  "ai:skills:manage",
  "ai:models:manage",
  "ai:knowledge:manage",
  "ai:tool:media_generate",
  "ai:mcp:manage",
  "ai:tool:mcp_registry_search",
  "ai:connectors:github",
  "ai:connectors:feishu",
  "ai:plugins:manage",
  "ai:triggers:manage",
  "ai:runs:view",
  "ai:evals:manage",
  "ai:delivery:manage",
  "training:tasks:manage",
  "training:records:view"
];

export function getModule(id: ModuleId) {
  return modules.find((module) => module.id === id);
}
