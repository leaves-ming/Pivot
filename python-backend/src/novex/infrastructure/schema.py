from __future__ import annotations

from dataclasses import dataclass

CORE_SCHEMA_TABLES_BY_DOMAIN = {
    "tenant": [
        "sys_tenant",
        "sys_tenant_user",
        "sys_tenant_role",
        "sys_tenant_user_role",
        "sys_resource_permission",
    ],
    "identity": [
        "sys_identity_provider",
        "sys_external_account",
        "sys_oauth_state",
    ],
    "knowledge": [
        "ai_dataset",
        "ai_document",
        "ai_parse_job",
        "ai_chunk",
        "ai_embedding",
        "ai_retrieval_hit",
    ],
    "training": [
        "ai_app",
        "training_task",
        "training_learning_progress",
        "training_quiz",
        "training_quiz_attempt",
        "training_feedback",
    ],
    "agent": [
        "ai_agent",
        "ai_agent_run",
        "ai_agent_trace",
    ],
    "eval": [
        "ai_eval_dataset",
        "ai_eval_case",
        "ai_eval_run",
        "ai_eval_result",
    ],
    "delivery": [
        "ai_template",
        "ai_delivery_apply",
        "ai_delivery_smoke_run",
    ],
    "production": [
        "ai_security_policy",
        "ai_observability_rule",
        "ai_backup_policy",
        "ai_data_retention_policy",
        "ai_deployment_profile",
        "ai_performance_baseline",
    ],
    "trace": [
        "ai_run",
        "ai_run_step",
        "ai_run_event",
        "ai_run_pause",
        "ai_trace_bundle",
        "ai_trace_replay",
        "ai_eval_capture",
    ],
    "queue": [
        "sys_job",
        "sys_job_dead_letter",
        "ai_agent_run_queue",
        "ai_provider_call_lease",
        "ai_agent_turn_item",
    ],
    "outbox": [
        "ai_agent_queue_outbox",
    ],
}

CORE_SCHEMA_TABLES = sorted(
    {table for tables in CORE_SCHEMA_TABLES_BY_DOMAIN.values() for table in tables}
)


@dataclass(frozen=True)
class SchemaReadiness:
    status: str
    checked_tables: list[str]
    missing_tables: list[str]
    detail: str

    @classmethod
    def not_configured(cls) -> "SchemaReadiness":
        return cls(
            status="not_configured",
            checked_tables=CORE_SCHEMA_TABLES,
            missing_tables=[],
            detail="DATABASE_URL is not configured",
        )

    @classmethod
    def failed(cls, detail: str) -> "SchemaReadiness":
        return cls(
            status="failed",
            checked_tables=CORE_SCHEMA_TABLES,
            missing_tables=[],
            detail=detail,
        )

    @classmethod
    def from_missing_tables(cls, missing_tables: list[str]) -> "SchemaReadiness":
        if missing_tables:
            return cls(
                status="blocked",
                checked_tables=CORE_SCHEMA_TABLES,
                missing_tables=missing_tables,
                detail="missing required schema tables: " + ", ".join(missing_tables),
            )
        return cls(
            status="ready",
            checked_tables=CORE_SCHEMA_TABLES,
            missing_tables=[],
            detail="required schema tables are present",
        )
