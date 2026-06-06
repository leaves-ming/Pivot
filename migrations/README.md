# Migrations

Migrations are grouped by foundation boundary:

- `0001_system_control_plane.sql`: tenants, resource permissions, quotas, identity, and secrets.
- `0002_ai_model_and_run.sql`: model registry, model routing, usage, Run Graph, and run events.
- `0003_ai_assets_and_capabilities.sql`: apps, knowledge assets, tools, connectors, plugins, triggers, media, memory, and eval.
- `0004_seed_poc_demo.sql`: deterministic POC seed data for the demo tenant, roles, model routes, training app, skills, tools, and eval set.
- `0005_audit_log.sql`: shared audit log target for control-plane and AI actions.
- `0006_seed_demo_acl.sql`: deterministic demo dataset ACL grants for customer admin and employee roles.
- `0007_seed_demo_role_permissions.sql`: idempotent correction for demo role permission coverage.
- `0008_scheduler_job.sql`: generic DB-backed scheduler job and dead-letter tables.
- `0009_knowledge_chunk_embedding_metadata.sql`: chunk and embedding metadata/index additions for M1 ingest.
- `0010_ai_retrieval_hit.sql`: retrieval hit trace storage for vector, keyword, hybrid, and rerank scores.
- `0011_ai_conversation.sql`: RAG conversation and message storage for M1 ask history.
- `0012_demo_dataset_acl_visibility.sql`: sets the demo training dataset to private so M1 ACL smokes exercise resource grants.
- `0013_seed_acl_smoke_tenants.sql`: adds users/routes for same-tenant role ACL and cross-tenant isolation smokes.
- `0014_training_app_mvp.sql`: M2 training app release/binding/role tables plus training task, quiz, progress, notification, feedback, and demo seed data.
- `0015_skill_manifest_mvp.sql`: M3 skill enablement, eval binding, skill run trace, demo skill manifest upgrade, and training quiz generation seed.
- `0016_tool_registry_mvp.sql`: M3 Tool Registry description/timeout metadata, call audit metadata, mock function tool seed, and demo tool permissions.
- `0017_media_image_tool.sql`: M3 media/image tool route, job metadata, demo image model/profile seed, and media tool permissions.
- `0018_github_identity_provider.sql`: M3 GitHub identity provider seed, OAuth state indexes, external account lookup, and login-only scope policy.
- `0019_github_connector_mvp.sql`: M3 GitHub connector seed, read-only repo/file tools, write placeholder, and connector/tool permissions.
- `0020_feishu_connector_mvp.sql`: M3 Feishu connector seed, group notification config, message tool schema/risk policy, and connector/tool permissions.
- `0021_plugin_manifest_mvp.sql`: M3 plugin manifest indexes, local plugin seed, capability discovery seed, installation seed, and plugin permissions.
- `0022_trigger_registry_mvp.sql`: M3 trigger event metadata, target job linkage, retry/dead-letter fields, indexes, and trigger permissions.
- `0023_mcp_gateway_mvp.sql`: M3 MCP server/tool indexes, demo MCP server/tool seed, Tool Registry MCP tool seed, and MCP permissions.
- `0024_agent_runtime_mvp.sql`: M4 agent runtime tables, prompt/tool/skill/policy bindings, agent run trace index, demo training agent seed, and agent permissions.
- `0025_eval_system_mvp.sql`: M5 eval indexes, feedback lookup index, and 20-case smoke eval seed covering RAG, intent, tool, ReAct, and security.
- `0026_delivery_templates_mvp.sql`: M6 delivery apply/smoke tables, template seeds, delivery permission, and default chat/knowledge/agent/training manifests.
- `0027_production_hardening_mvp.sql`: M7 security policies, observability rules, backup/restore/retention/deployment/performance baselines, model endpoint hardening, and hot-path indexes.
- `0028_resource_permission_inheritance.sql`: M0 resource ACL parent lookup index and deterministic inheritance smoke grants.
- `0029_eval_delivery_production_completion.sql`: M4-M7 completion support for eval review status, production soak runs, private model fallback policy, extra observability rules, and RabbitMQ deployment metadata.
- `0030_agent_runtime_queue.sql`: P3 agent queue, queue outbox, provider call lease, and agent turn item ledger tables.
- `0031_delivery_customer_service_agent_template.sql`: P5 customer-service-agent delivery template seed.
- `0032_agent_workspace_code_agent_read_file.sql`: P5 Code Agent read-only file tool binding for agent workspace.
- `0033_model_route_circuit_breaker.sql`: P6 model route circuit breaker table, seeded route breaker state, and production observability rule.
- `0034_demo_model_egress_approval.sql`: marks the seeded demo model deployment with explicit public egress approval for production readiness.
- `0035_model_ops_alert_delivery.sql`: P6 model ops alert and alert delivery tables plus alert-oriented observability rules.
- `0036_trace_bundle_replay_eval_capture.sql`: P6 trace bundle, replay request, and eval capture structures plus trace observability rules.
- `0037_rollout_policy_gray_strategy.sql`: P6 rollout policy, staged gray strategy, rollout events, and rollout observability rules.

SQL favors explicit tenant fields and JSONB policy/config columns at this stage. Later migrations can normalize fields that become hot paths.

Remote `saberc8/Pivot` date-based migrations are mapped in [`docs/REMOTE_MIGRATION_MAPPING.md`](../docs/REMOTE_MIGRATION_MAPPING.md). Do not copy remote `backend/migrations/YYYYMMDD*.sql` files into this directory; add a new local `NNNN_*.sql` migration instead.
