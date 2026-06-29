# Pivot / Pivot AI Agent Foundation

Pivot 是一个面向企业交付的 AI Agent Foundation。它不是单点聊天应用，而是一套可复用的多租户 AI 基座，统一管理租户、权限、知识库、模型路由、RAG、Agent Runtime、工具、连接器、MCP、插件、触发器、评测、审计和交付模板。

Pivot is an enterprise AI Agent Foundation. It is not a single chatbot, but a reusable multi-tenant AI platform for tenant control, permissions, knowledge bases, model routing, RAG, Agent Runtime, tools, connectors, MCP, plugins, triggers, evals, audit, and delivery templates.

## 快速启动 / Quick Start

准备基础依赖：Node.js + npm、Python 3.11、uv、Docker Compose。

Install the basic dependencies: Node.js + npm, Python 3.11, uv, and Docker Compose.

```bash
npm install
make infra-up
cp .env.example .env
export DATABASE_URL=postgres://pivot:pivot@localhost:55432/pivot
make db-create
make db-migrate
PIVOT_PYTHON_HTTP_ADDR=127.0.0.1:62601 uv run --project python-backend pivot-api
```

另开终端启动前端：

Start the frontend in another terminal:

```bash
npm run dev:admin
npm run dev:training
```

默认入口：

Default entry points:

- Admin 控制面 / Admin control plane: `http://localhost:3000`
- Training App 前台 / Training app: `http://localhost:3002` if the default Next.js port is available
- Backend API: `http://127.0.0.1:62601`
- PostgreSQL: `localhost:55432`
- MinIO: `http://localhost:9000`
- Milvus: `http://localhost:19530`

## 环境配置 / Environment

核心环境变量见 `.env.example`。本地 POC 默认使用 PostgreSQL、local/S3-compatible asset store、Milvus Standalone、PostgreSQL job queue、deterministic/mock model providers。

See `.env.example` for the full environment contract. The local POC defaults to PostgreSQL, local or S3-compatible asset storage, Milvus Standalone, PostgreSQL-backed jobs, and deterministic/mock model providers.

关键变量：

Key variables:

- `DATABASE_URL`: PostgreSQL connection string.
- `PIVOT_PYTHON_HTTP_ADDR`: Python backend listen address, default local POC `127.0.0.1:62601`.
- `PIVOT_AUTO_MIGRATE`: whether backend runs migrations on startup.
- `PIVOT_SECRET_KEY_BASE64`: AES-256 key for local secret encryption.
- `PIVOT_SECRET_MANAGER`: `local_aes_gcm`, `vault`, or `kms`.
- `PIVOT_OBJECT_STORE_BACKEND`: `local`, `minio`, `s3`, or `oss`.
- `PIVOT_MILVUS_ENDPOINT`: Milvus HTTP endpoint.
- `PIVOT_QUEUE_BACKEND`: `postgres` or `rabbitmq`.
- `PIVOT_OTEL_ENDPOINT`: OpenTelemetry collector endpoint.
- `PIVOT_PRIVATE_MODEL_REQUIRED`: disables public model fallback for private deployments.

## 常用检查 / Common Checks

```bash
make python-backend-fmt
make python-backend-typecheck
make python-backend-test
make python-backend-contract
npm run typecheck
make python-check
make json-check
make migration-check
make rag-smoke-eval
make rag-acl-smoke
make eval-system-smoke
make delivery-smoke
make production-readiness
make perf-smoke
```

## 仓库结构 / Repository Layout

```text
python-backend/          FastAPI API、application services、repositories、agent/eval workers
services/parser-worker/  Python parser sidecar，负责 PDF/Office/Markdown/TXT/HTML/CSV/XLSX/OCR 占位
services/model-runtime/  可选模型 runtime sidecar
admin/                   Next.js 管理控制面
apps/chat-web/           默认 chat/knowledge 前台
apps/training-web/       AI 员工培训前台
apps/agent-workspace/    Agent 运行过程工作台
templates/               客户交付模板、默认角色、skills、eval sets
infra/                   Docker Compose、Grafana dashboard、部署基础设施
migrations/              PostgreSQL schema 和 seed data
docs/                    架构、规格、实施计划、运行手册、ADR
```

## 架构边界 / Architecture Boundaries

Pivot 的核心边界是：控制面和后端主线在 `python-backend/`，重依赖解析和模型 runtime sidecar 在 `services/*`，客户前台在 `apps/*`，交付配置在 `templates/*`。

The main boundary is: `python-backend/` owns the control plane and backend mainline, `services/*` owns heavy sidecars and model runtimes, `apps/*` owns customer-facing applications, and `templates/*` owns delivery configuration.

不可绕过的规则：

Non-bypassable rules:

- 所有模型调用必须经过 Python model application service 和 provider adapter。All model calls must go through the Python model application service and provider adapter.
- 所有运行态必须写入 Run Graph。All runtime state must be recorded in Run Graph.
- 所有外部动作必须进入 Tool Registry。All external actions must enter Tool Registry.
- 所有知识库、工具、会话、eval、asset 都必须带 `tenant_id` 并经过权限/ACL。All AI resources must carry `tenant_id` and pass permission/ACL checks.
- Sidecar 不能直接修改核心业务表。Sidecars must not directly mutate core business tables.
- 高风险工具默认需要审批。High-risk tools require approval by default.

## 主要文档 / Key Documents

- [架构 / Architecture](docs/ARCHITECTURE.md)
- [规格 / Spec](docs/SPEC.md)
- [实施计划 / Implementation Plan](docs/IMPLEMENTATION_PLAN.md)
- [本地运行手册 / Local Runbook](docs/RUNBOOK.md)
- [开发规范 / Development Standards](docs/DEVELOPMENT.md)
- [生产加固 / Production Hardening](docs/PRODUCTION_HARDENING.md)
- [ADR / Architecture Decision Records](docs/adr/README.md)
