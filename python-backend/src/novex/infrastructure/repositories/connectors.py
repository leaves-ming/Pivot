from __future__ import annotations

import json
from decimal import Decimal
from typing import Any, Mapping

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from pivot.domain.connectors import (
    ConnectorCredentialSummary,
    FeishuConnectorSummary,
    FeishuGroupConfig,
    FeishuTool,
    GitHubConnectorSummary,
    McpServerSummary,
    McpToolCallContext,
    McpToolSummary,
    MediaAssetPreview,
    MediaAssetSummary,
    MediaJobSummary,
    MediaModelRoute,
    MediaTool,
)
from pivot.infrastructure.repositories.base import Repository, json_object

GITHUB_CONNECTOR_CODE = "github_connector"
FEISHU_CONNECTOR_CODE = "feishu_connector"


class ConnectorRepository(Repository):
    def __init__(self, session: AsyncSession, tenant_id: str) -> None:
        super().__init__(session, tenant_id)

    async def github_summary(self) -> GitHubConnectorSummary | None:
        result = await self.session.execute(
            text(
                """
                SELECT
                    connector.id::text AS id,
                    connector.code,
                    connector.provider,
                    connector.auth_type,
                    connector.config_schema,
                    connector.enabled,
                    COUNT(credential.id) AS credential_count,
                    connector.created_at::text AS created_at,
                    connector.updated_at::text AS updated_at
                FROM ai_connector connector
                LEFT JOIN ai_connector_credential credential
                    ON credential.connector_id = connector.id
                WHERE connector.tenant_id = CAST(:tenant_id AS uuid)
                  AND connector.code = :connector_code
                GROUP BY connector.id
                LIMIT 1
                """
            ),
            {**self.tenant_bindings, "connector_code": GITHUB_CONNECTOR_CODE},
        )
        row = result.mappings().first()
        return _github_summary_from_row(row) if row is not None else None

    async def feishu_summary(self) -> FeishuConnectorSummary | None:
        result = await self.session.execute(
            text(
                """
                SELECT
                    connector.id::text AS id,
                    connector.code,
                    connector.provider,
                    connector.auth_type,
                    connector.config_schema,
                    connector.enabled,
                    COUNT(DISTINCT credential.id) AS credential_count,
                    COUNT(DISTINCT group_config.id) AS group_count,
                    connector.created_at::text AS created_at,
                    connector.updated_at::text AS updated_at
                FROM ai_connector connector
                LEFT JOIN ai_connector_credential credential
                    ON credential.connector_id = connector.id
                LEFT JOIN ai_feishu_group_config group_config
                    ON group_config.connector_id = connector.id
                WHERE connector.tenant_id = CAST(:tenant_id AS uuid)
                  AND connector.code = :connector_code
                GROUP BY connector.id
                LIMIT 1
                """
            ),
            {**self.tenant_bindings, "connector_code": FEISHU_CONNECTOR_CODE},
        )
        row = result.mappings().first()
        return _feishu_summary_from_row(row) if row is not None else None

    async def github_credential(
        self,
        *,
        connector_id: str,
        user_id: str,
    ) -> ConnectorCredentialSummary | None:
        result = await self.session.execute(
            text(
                f"""
                {CREDENTIAL_SUMMARY_SQL}
                  AND credential.scope_type = 'user'
                  AND credential.scope_id = CAST(:user_id AS uuid)
                ORDER BY credential.created_at DESC
                LIMIT 1
                """
            ),
            {**self.tenant_bindings, "connector_id": connector_id, "user_id": user_id},
        )
        row = result.mappings().first()
        return _credential_from_row(row) if row is not None else None

    async def feishu_credential(
        self,
        *,
        connector_id: str,
    ) -> ConnectorCredentialSummary | None:
        result = await self.session.execute(
            text(
                f"""
                {CREDENTIAL_SUMMARY_SQL}
                  AND credential.scope_type = 'tenant'
                  AND credential.scope_id = CAST(:tenant_id AS uuid)
                ORDER BY credential.created_at DESC
                LIMIT 1
                """
            ),
            {**self.tenant_bindings, "connector_id": connector_id},
        )
        row = result.mappings().first()
        return _credential_from_row(row) if row is not None else None

    async def credential_by_id(self, credential_id: str) -> ConnectorCredentialSummary | None:
        result = await self.session.execute(
            text(
                f"""
                {CREDENTIAL_SUMMARY_SQL}
                  AND credential.id = CAST(:credential_id AS uuid)
                LIMIT 1
                """
            ),
            {**self.tenant_bindings, "connector_id": None, "credential_id": credential_id},
        )
        row = result.mappings().first()
        return _credential_from_row(row) if row is not None else None

    async def create_secret(
        self,
        *,
        scope_type: str,
        scope_id: str,
        key_name: str,
        plaintext: str,
        created_by: str,
    ) -> str:
        version_result = await self.session.execute(
            text(
                """
                SELECT COALESCE(MAX(key_version), 0) + 1
                FROM sys_secret
                WHERE scope_type = :scope_type
                  AND scope_id IS NOT DISTINCT FROM CAST(:scope_id AS uuid)
                  AND key_name = :key_name
                """
            ),
            {"scope_type": scope_type, "scope_id": scope_id, "key_name": key_name},
        )
        key_version = int(version_result.scalar_one_or_none() or 1)
        result = await self.session.execute(
            text(
                """
                INSERT INTO sys_secret (
                    scope_type,
                    scope_id,
                    key_name,
                    key_version,
                    ciphertext,
                    masked_value,
                    created_by
                )
                VALUES (
                    :scope_type,
                    CAST(:scope_id AS uuid),
                    :key_name,
                    :key_version,
                    :ciphertext,
                    :masked_value,
                    CAST(:created_by AS uuid)
                )
                RETURNING id::text
                """
            ),
            {
                "scope_type": scope_type,
                "scope_id": scope_id,
                "key_name": key_name,
                "key_version": key_version,
                "ciphertext": _development_ciphertext(plaintext),
                "masked_value": _mask_secret(plaintext),
                "created_by": created_by,
            },
        )
        secret_id = result.scalar_one_or_none()
        if secret_id is None:
            raise ValueError("secret insert did not return id")
        return str(secret_id)

    async def upsert_credential(
        self,
        *,
        connector_id: str,
        scope_type: str,
        scope_id: str,
        auth_type: str,
        secret_ref: str,
        scopes: list[str],
    ) -> str:
        result = await self.session.execute(
            text(
                """
                INSERT INTO ai_connector_credential (
                    tenant_id,
                    connector_id,
                    scope_type,
                    scope_id,
                    auth_type,
                    secret_ref,
                    scopes
                )
                VALUES (
                    CAST(:tenant_id AS uuid),
                    CAST(:connector_id AS uuid),
                    :scope_type,
                    CAST(:scope_id AS uuid),
                    :auth_type,
                    CAST(:secret_ref AS uuid),
                    :scopes
                )
                ON CONFLICT (connector_id, scope_type, scope_id)
                DO UPDATE SET
                    auth_type = EXCLUDED.auth_type,
                    secret_ref = EXCLUDED.secret_ref,
                    scopes = EXCLUDED.scopes
                RETURNING id::text
                """
            ),
            {
                **self.tenant_bindings,
                "connector_id": connector_id,
                "scope_type": scope_type,
                "scope_id": scope_id,
                "auth_type": auth_type,
                "secret_ref": secret_ref,
                "scopes": scopes,
            },
        )
        credential_id = result.scalar_one_or_none()
        if credential_id is None:
            raise ValueError("connector credential upsert did not return id")
        return str(credential_id)

    async def list_feishu_groups(self, *, connector_id: str) -> list[FeishuGroupConfig]:
        result = await self.session.execute(
            text(
                """
                SELECT
                    group_config.id::text AS id,
                    group_config.connector_id::text AS connector_id,
                    group_config.name,
                    group_config.chat_id,
                    group_config.message_template,
                    group_config.enabled,
                    group_config.metadata,
                    group_config.created_at::text AS created_at,
                    group_config.updated_at::text AS updated_at
                FROM ai_feishu_group_config group_config
                WHERE group_config.tenant_id = CAST(:tenant_id AS uuid)
                  AND group_config.connector_id = CAST(:connector_id AS uuid)
                ORDER BY group_config.updated_at DESC
                """
            ),
            {**self.tenant_bindings, "connector_id": connector_id},
        )
        return [_feishu_group_from_row(row) for row in result.mappings().all()]

    async def upsert_feishu_group(
        self,
        *,
        connector_id: str,
        name: str,
        chat_id: str,
        message_template: str,
        enabled: bool,
        metadata: dict[str, Any],
    ) -> str:
        result = await self.session.execute(
            text(
                """
                INSERT INTO ai_feishu_group_config (
                    tenant_id,
                    connector_id,
                    name,
                    chat_id,
                    message_template,
                    enabled,
                    metadata
                )
                VALUES (
                    CAST(:tenant_id AS uuid),
                    CAST(:connector_id AS uuid),
                    :name,
                    :chat_id,
                    :message_template,
                    :enabled,
                    CAST(:metadata AS jsonb)
                )
                ON CONFLICT (tenant_id, connector_id, chat_id)
                DO UPDATE SET
                    name = EXCLUDED.name,
                    message_template = EXCLUDED.message_template,
                    enabled = EXCLUDED.enabled,
                    metadata = EXCLUDED.metadata,
                    updated_at = now()
                RETURNING id::text
                """
            ),
            {
                **self.tenant_bindings,
                "connector_id": connector_id,
                "name": name,
                "chat_id": chat_id,
                "message_template": message_template,
                "enabled": enabled,
                "metadata": json.dumps(metadata),
            },
        )
        group_id = result.scalar_one_or_none()
        if group_id is None:
            raise ValueError("Feishu group upsert did not return id")
        return str(group_id)

    async def feishu_group_by_id(self, group_id: str) -> FeishuGroupConfig | None:
        result = await self.session.execute(
            text(
                """
                SELECT
                    group_config.id::text AS id,
                    group_config.connector_id::text AS connector_id,
                    group_config.name,
                    group_config.chat_id,
                    group_config.message_template,
                    group_config.enabled,
                    group_config.metadata,
                    group_config.created_at::text AS created_at,
                    group_config.updated_at::text AS updated_at
                FROM ai_feishu_group_config group_config
                WHERE group_config.tenant_id = CAST(:tenant_id AS uuid)
                  AND group_config.id = CAST(:group_id AS uuid)
                LIMIT 1
                """
            ),
            {**self.tenant_bindings, "group_id": group_id},
        )
        row = result.mappings().first()
        return _feishu_group_from_row(row) if row is not None else None

    async def default_feishu_chat_id(self) -> str | None:
        result = await self.session.execute(
            text(
                """
                SELECT chat_id
                FROM ai_feishu_group_config
                WHERE tenant_id = CAST(:tenant_id AS uuid)
                  AND enabled = true
                ORDER BY updated_at DESC
                LIMIT 1
                """
            ),
            self.tenant_bindings,
        )
        value = result.scalar_one_or_none()
        return str(value) if value is not None else None

    async def feishu_tool(self) -> FeishuTool | None:
        result = await self.session.execute(
            text(
                """
                SELECT id::text AS id, risk_level, approval_policy
                FROM ai_tool
                WHERE tenant_id = CAST(:tenant_id AS uuid)
                  AND code = 'feishu_notify'
                  AND enabled = true
                LIMIT 1
                """
            ),
            self.tenant_bindings,
        )
        row = result.mappings().first()
        if row is None:
            return None
        return FeishuTool(
            id=str(row["id"]),
            risk_level=str(row["risk_level"]),
            approval_policy=json_object(row.get("approval_policy")),
        )

    async def insert_tool_call(
        self,
        *,
        tool_id: str,
        status: str,
        input: dict[str, Any],
        output: dict[str, Any],
        risk_result: dict[str, Any],
        approved_by: str | None,
        latency_ms: int | None,
        error_message: str | None,
        metadata: dict[str, Any],
    ) -> str:
        result = await self.session.execute(
            text(
                """
                INSERT INTO ai_tool_call (
                    tenant_id,
                    tool_id,
                    status,
                    input,
                    output,
                    risk_result,
                    approved_by,
                    cost,
                    latency_ms,
                    error_message,
                    metadata,
                    finished_at
                )
                VALUES (
                    CAST(:tenant_id AS uuid),
                    CAST(:tool_id AS uuid),
                    :status,
                    CAST(:input AS jsonb),
                    CAST(:output AS jsonb),
                    CAST(:risk_result AS jsonb),
                    CAST(:approved_by AS uuid),
                    0,
                    :latency_ms,
                    :error_message,
                    CAST(:metadata AS jsonb),
                    CASE WHEN :status IN ('succeeded', 'failed') THEN now() ELSE NULL END
                )
                RETURNING id::text
                """
            ),
            {
                **self.tenant_bindings,
                "tool_id": tool_id,
                "status": status,
                "input": json.dumps(input),
                "output": json.dumps(output),
                "risk_result": json.dumps(risk_result),
                "approved_by": approved_by,
                "latency_ms": latency_ms,
                "error_message": error_message,
                "metadata": json.dumps(metadata),
            },
        )
        call_id = result.scalar_one_or_none()
        if call_id is None:
            raise ValueError("tool call insert did not return id")
        return str(call_id)

    async def upsert_training_notification(
        self,
        *,
        task_id: str,
        user_id: str,
        chat_id: str,
        title: str,
        message: str,
        delivery_id: str,
    ) -> str:
        result = await self.session.execute(
            text(
                """
                INSERT INTO training_notification_status (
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
                    CAST(:tenant_id AS uuid),
                    CAST(:task_id AS uuid),
                    CAST(:user_id AS uuid),
                    'feishu',
                    'sent',
                    now(),
                    now(),
                    CAST(:metadata AS jsonb)
                )
                ON CONFLICT (task_id, user_id, channel)
                DO UPDATE SET
                    status = EXCLUDED.status,
                    scheduled_at = EXCLUDED.scheduled_at,
                    sent_at = EXCLUDED.sent_at,
                    metadata = EXCLUDED.metadata,
                    updated_at = now()
                RETURNING id::text
                """
            ),
            {
                **self.tenant_bindings,
                "task_id": task_id,
                "user_id": user_id,
                "metadata": json.dumps(
                    {
                        "title": title,
                        "message": message,
                        "chat_id": chat_id,
                        "delivery_id": delivery_id,
                        "mode": "mock",
                    }
                ),
            },
        )
        notification_id = result.scalar_one_or_none()
        if notification_id is None:
            raise ValueError("training notification upsert did not return id")
        return str(notification_id)

    async def list_mcp_servers(self) -> list[McpServerSummary]:
        result = await self.session.execute(text(MCP_SERVER_SQL), self.tenant_bindings)
        return [_mcp_server_from_row(row) for row in result.mappings().all()]

    async def mcp_server_by_id(self, server_id: str) -> McpServerSummary | None:
        result = await self.session.execute(
            text(MCP_SERVER_BY_ID_SQL),
            {**self.tenant_bindings, "server_id": server_id},
        )
        row = result.mappings().first()
        return _mcp_server_from_row(row) if row is not None else None

    async def insert_mcp_server(
        self,
        *,
        name: str,
        endpoint: str,
        secret_ref: str | None,
        enabled: bool,
    ) -> str:
        result = await self.session.execute(
            text(
                """
                INSERT INTO ai_mcp_server (
                    tenant_id,
                    name,
                    endpoint,
                    secret_ref,
                    enabled
                )
                VALUES (
                    CAST(:tenant_id AS uuid),
                    :name,
                    :endpoint,
                    CAST(:secret_ref AS uuid),
                    :enabled
                )
                RETURNING id::text
                """
            ),
            {
                **self.tenant_bindings,
                "name": name,
                "endpoint": endpoint,
                "secret_ref": secret_ref,
                "enabled": enabled,
            },
        )
        server_id = result.scalar_one_or_none()
        if server_id is None:
            raise ValueError("MCP server insert did not return id")
        return str(server_id)

    async def enable_mcp_server(self, *, server_id: str, enabled: bool) -> bool:
        result = await self.session.execute(
            text(
                """
                UPDATE ai_mcp_server
                SET enabled = :enabled,
                    updated_at = now()
                WHERE tenant_id = CAST(:tenant_id AS uuid)
                  AND id = CAST(:server_id AS uuid)
                RETURNING id::text
                """
            ),
            {**self.tenant_bindings, "server_id": server_id, "enabled": enabled},
        )
        return result.scalar_one_or_none() is not None

    async def upsert_mcp_tool(
        self,
        *,
        server_id: str,
        name: str,
        schema: dict[str, Any],
    ) -> str:
        result = await self.session.execute(
            text(
                """
                INSERT INTO ai_mcp_tool (
                    mcp_server_id,
                    name,
                    schema
                )
                VALUES (
                    CAST(:server_id AS uuid),
                    :name,
                    CAST(:schema AS jsonb)
                )
                ON CONFLICT (mcp_server_id, name)
                DO UPDATE SET
                    schema = EXCLUDED.schema,
                    discovered_at = now()
                RETURNING id::text
                """
            ),
            {"server_id": server_id, "name": name, "schema": json.dumps(schema)},
        )
        tool_id = result.scalar_one_or_none()
        if tool_id is None:
            raise ValueError("MCP tool upsert did not return id")
        return str(tool_id)

    async def upsert_mcp_registry_tool(
        self,
        *,
        server: McpServerSummary,
        mcp_tool_id: str,
        tool_name: str,
        schema: dict[str, Any],
    ) -> None:
        code = f"mcp_{_normalize_code(tool_name)}"
        input_schema = json_object(schema.get("input_schema"))
        output_schema = json_object(schema.get("output_schema"))
        await self.session.execute(
            text(
                """
                INSERT INTO ai_tool (
                    tenant_id,
                    code,
                    name,
                    description,
                    tool_type,
                    input_schema,
                    output_schema,
                    permission_code,
                    risk_level,
                    approval_policy,
                    timeout_seconds,
                    metadata,
                    enabled
                )
                VALUES (
                    CAST(:tenant_id AS uuid),
                    :code,
                    :name,
                    :description,
                    'mcp',
                    CAST(:input_schema AS jsonb),
                    CAST(:output_schema AS jsonb),
                    :permission_code,
                    'medium',
                    '{"mode": "auto"}'::jsonb,
                    20,
                    CAST(:metadata AS jsonb),
                    true
                )
                ON CONFLICT (tenant_id, code)
                DO UPDATE SET
                    name = EXCLUDED.name,
                    description = EXCLUDED.description,
                    input_schema = EXCLUDED.input_schema,
                    output_schema = EXCLUDED.output_schema,
                    permission_code = EXCLUDED.permission_code,
                    metadata = EXCLUDED.metadata,
                    enabled = EXCLUDED.enabled,
                    updated_at = now()
                """
            ),
            {
                **self.tenant_bindings,
                "code": code,
                "name": f"MCP {tool_name}",
                "description": f"Proxy call skeleton for {tool_name} on {server.name}.",
                "input_schema": json.dumps(input_schema),
                "output_schema": json.dumps(output_schema),
                "permission_code": f"ai:tool:{code}",
                "metadata": json.dumps(
                    {
                        "executor": "mcp_gateway",
                        "mcp_server_id": server.id,
                        "mcp_tool_id": mcp_tool_id,
                        "mcp_tool_name": tool_name,
                    }
                ),
            },
        )

    async def list_mcp_tools(self) -> list[McpToolSummary]:
        result = await self.session.execute(text(MCP_TOOL_SQL), self.tenant_bindings)
        return [_mcp_tool_from_row(row) for row in result.mappings().all()]

    async def mcp_tool_permission(self, mcp_tool_id: str) -> str | None:
        result = await self.session.execute(
            text(
                """
                SELECT tool.permission_code
                FROM ai_mcp_tool mcp_tool
                JOIN ai_mcp_server server ON server.id = mcp_tool.mcp_server_id
                JOIN ai_tool tool
                  ON tool.tenant_id = server.tenant_id
                 AND tool.metadata->>'mcp_tool_id' = mcp_tool.id::text
                WHERE server.tenant_id = CAST(:tenant_id AS uuid)
                  AND mcp_tool.id = CAST(:mcp_tool_id AS uuid)
                  AND tool.enabled = true
                LIMIT 1
                """
            ),
            {**self.tenant_bindings, "mcp_tool_id": mcp_tool_id},
        )
        value = result.scalar_one_or_none()
        return str(value) if value is not None else None

    async def mcp_tool_call_context(self, mcp_tool_id: str) -> McpToolCallContext | None:
        result = await self.session.execute(
            text(
                """
                SELECT
                    mcp_tool.id::text AS mcp_tool_id,
                    mcp_tool.name AS mcp_tool_name,
                    server.name AS server_name,
                    tool.id::text AS tool_id,
                    tool.permission_code,
                    tool.risk_level,
                    tool.approval_policy,
                    tool.output_schema
                FROM ai_mcp_tool mcp_tool
                JOIN ai_mcp_server server ON server.id = mcp_tool.mcp_server_id
                JOIN ai_tool tool
                  ON tool.tenant_id = server.tenant_id
                 AND tool.metadata->>'mcp_tool_id' = mcp_tool.id::text
                WHERE server.tenant_id = CAST(:tenant_id AS uuid)
                  AND mcp_tool.id = CAST(:mcp_tool_id AS uuid)
                  AND server.enabled = true
                  AND tool.enabled = true
                LIMIT 1
                """
            ),
            {**self.tenant_bindings, "mcp_tool_id": mcp_tool_id},
        )
        row = result.mappings().first()
        return _mcp_tool_call_context_from_row(row) if row is not None else None

    async def list_media_jobs(self) -> list[MediaJobSummary]:
        result = await self.session.execute(
            text(f"{MEDIA_JOB_SUMMARY_SQL} ORDER BY job.created_at DESC LIMIT 100"),
            self.tenant_bindings,
        )
        return [_media_job_from_row(row) for row in result.mappings().all()]

    async def media_tool(self) -> MediaTool | None:
        result = await self.session.execute(
            text(
                """
                SELECT
                    id::text AS id,
                    code,
                    name,
                    permission_code,
                    risk_level,
                    approval_policy,
                    enabled
                FROM ai_tool
                WHERE tenant_id = CAST(:tenant_id AS uuid)
                  AND code = 'media_generate_image'
                LIMIT 1
                """
            ),
            self.tenant_bindings,
        )
        row = result.mappings().first()
        return _media_tool_from_row(row) if row is not None else None

    async def media_model_route(self) -> MediaModelRoute | None:
        result = await self.session.execute(
            text(
                """
                SELECT
                    provider.provider_type,
                    deployment.id::text AS deployment_id,
                    deployment.endpoint,
                    profile.id::text AS model_profile_id,
                    profile.model_name
                FROM ai_model_route route
                JOIN ai_model_profile profile ON profile.id = route.model_profile_id
                JOIN ai_model_deployment deployment ON deployment.id = profile.deployment_id
                JOIN ai_model_provider provider ON provider.id = deployment.provider_id
                WHERE route.tenant_id = CAST(:tenant_id AS uuid)
                  AND route.task = 'media.image.generate'
                  AND route.model_kind = 'vlm'
                  AND route.enabled = true
                  AND profile.enabled = true
                  AND deployment.enabled = true
                  AND provider.enabled = true
                ORDER BY route.priority ASC, route.created_at DESC
                LIMIT 1
                """
            ),
            self.tenant_bindings,
        )
        row = result.mappings().first()
        return _media_model_route_from_row(row) if row is not None else None

    async def insert_media_tool_call(
        self,
        *,
        tool_id: str,
        user_id: str,
        tool_code: str,
        tool_name: str,
        permission_code: str,
        input: dict[str, Any],
        policy_result: dict[str, Any],
        metadata: dict[str, Any],
    ) -> str:
        result = await self.session.execute(
            text(
                """
                INSERT INTO ai_tool_call (
                    tenant_id,
                    tool_id,
                    status,
                    input,
                    output,
                    risk_result,
                    cost,
                    metadata
                )
                VALUES (
                    CAST(:tenant_id AS uuid),
                    CAST(:tool_id AS uuid),
                    'running',
                    CAST(:input AS jsonb),
                    '{}'::jsonb,
                    CAST(:risk_result AS jsonb),
                    0,
                    CAST(:metadata AS jsonb)
                )
                RETURNING id::text
                """
            ),
            {
                **self.tenant_bindings,
                "tool_id": tool_id,
                "input": json.dumps(input),
                "risk_result": json.dumps(policy_result),
                "metadata": json.dumps(
                    {
                        "source": "admin_media_page",
                        "executor": "media_generation",
                        "tool_code": tool_code,
                        "tool_name": tool_name,
                        "permission_code": permission_code,
                        "actor_user_id": user_id,
                        "request": metadata,
                    }
                ),
            },
        )
        tool_call_id = result.scalar_one_or_none()
        if tool_call_id is None:
            raise ValueError("media tool call insert did not return id")
        return str(tool_call_id)

    async def insert_media_job(
        self,
        *,
        tool_call_id: str,
        model_profile_id: str,
        prompt: str,
        policy_result: dict[str, Any],
        metadata: dict[str, Any],
    ) -> str:
        result = await self.session.execute(
            text(
                """
                INSERT INTO ai_media_job (
                    tenant_id,
                    tool_call_id,
                    model_profile_id,
                    status,
                    prompt,
                    policy_result,
                    metadata
                )
                VALUES (
                    CAST(:tenant_id AS uuid),
                    CAST(:tool_call_id AS uuid),
                    CAST(:model_profile_id AS uuid),
                    'queued',
                    :prompt,
                    CAST(:policy_result AS jsonb),
                    CAST(:metadata AS jsonb)
                )
                RETURNING id::text
                """
            ),
            {
                **self.tenant_bindings,
                "tool_call_id": tool_call_id,
                "model_profile_id": model_profile_id,
                "prompt": prompt,
                "policy_result": json.dumps(policy_result),
                "metadata": json.dumps(metadata),
            },
        )
        media_job_id = result.scalar_one_or_none()
        if media_job_id is None:
            raise ValueError("media job insert did not return id")
        return str(media_job_id)

    async def enqueue_media_job(self, *, media_job_id: str, tool_call_id: str) -> str:
        result = await self.session.execute(
            text(
                """
                INSERT INTO sys_job (
                    tenant_id,
                    job_type,
                    queue,
                    status,
                    max_retries,
                    payload
                )
                VALUES (
                    CAST(:tenant_id AS uuid),
                    'media_job',
                    'media',
                    'running',
                    2,
                    CAST(:payload AS jsonb)
                )
                RETURNING id::text
                """
            ),
            {
                **self.tenant_bindings,
                "payload": json.dumps(
                    {
                        "media_job_id": media_job_id,
                        "tool_call_id": tool_call_id,
                        "executor": "mock_media_provider",
                    }
                ),
            },
        )
        scheduler_job_id = result.scalar_one_or_none()
        if scheduler_job_id is None:
            raise ValueError("media scheduler job insert did not return id")
        return str(scheduler_job_id)

    async def mark_media_job_running(self, media_job_id: str) -> None:
        await self.session.execute(
            text(
                """
                UPDATE ai_media_job
                SET status = 'running',
                    updated_at = now()
                WHERE tenant_id = CAST(:tenant_id AS uuid)
                  AND id = CAST(:media_job_id AS uuid)
                """
            ),
            {**self.tenant_bindings, "media_job_id": media_job_id},
        )

    async def insert_media_asset(
        self,
        *,
        media_job_id: str,
        prompt: str,
        style: str,
        size: str,
        model: MediaModelRoute,
        svg: str,
    ) -> str:
        result = await self.session.execute(
            text(
                """
                INSERT INTO ai_media_asset (
                    tenant_id,
                    media_job_id,
                    storage_uri,
                    mime_type,
                    metadata
                )
                VALUES (
                    CAST(:tenant_id AS uuid),
                    CAST(:media_job_id AS uuid),
                    :storage_uri,
                    'image/svg+xml',
                    CAST(:metadata AS jsonb)
                )
                RETURNING id::text
                """
            ),
            {
                **self.tenant_bindings,
                "media_job_id": media_job_id,
                "storage_uri": f"pivot://media/{media_job_id}/preview.svg",
                "metadata": json.dumps(
                    {
                        "prompt": prompt,
                        "style": style,
                        "size": size,
                        "model_name": model.model_name,
                        "provider_type": model.provider_type,
                        "preview_svg": svg,
                        "provider_runtime": "mock",
                        "provider_fallback_reason": "python_backend_deterministic_media",
                        "provider_asset_uri": None,
                        "provider_mime_type": None,
                        "provider_status": "succeeded",
                    }
                ),
            },
        )
        asset_id = result.scalar_one_or_none()
        if asset_id is None:
            raise ValueError("media asset insert did not return id")
        return str(asset_id)

    async def mark_media_job_succeeded(
        self,
        media_job_id: str,
        asset_id: str,
        latency_ms: int,
    ) -> None:
        await self.session.execute(
            text(
                """
                UPDATE ai_media_job
                SET status = 'succeeded',
                    asset_id = CAST(:asset_id AS uuid),
                    cost = 0,
                    latency_ms = :latency_ms,
                    updated_at = now()
                WHERE tenant_id = CAST(:tenant_id AS uuid)
                  AND id = CAST(:media_job_id AS uuid)
                """
            ),
            {
                **self.tenant_bindings,
                "media_job_id": media_job_id,
                "asset_id": asset_id,
                "latency_ms": latency_ms,
            },
        )

    async def mark_scheduler_job_succeeded(
        self,
        scheduler_job_id: str,
        output: dict[str, Any],
    ) -> None:
        await self.session.execute(
            text(
                """
                UPDATE sys_job
                SET status = 'succeeded',
                    result = CAST(:result AS jsonb),
                    completed_at = now(),
                    updated_at = now()
                WHERE tenant_id = CAST(:tenant_id AS uuid)
                  AND id = CAST(:scheduler_job_id AS uuid)
                """
            ),
            {
                **self.tenant_bindings,
                "scheduler_job_id": scheduler_job_id,
                "result": json.dumps(output),
            },
        )

    async def record_media_model_usage(
        self,
        *,
        model: MediaModelRoute,
        prompt: str,
        latency_ms: int,
    ) -> None:
        await self.session.execute(
            text(
                """
                INSERT INTO ai_model_usage (
                    tenant_id,
                    model_profile_id,
                    task,
                    input_units,
                    output_units,
                    estimated_cost,
                    latency_ms,
                    status,
                    metadata
                )
                VALUES (
                    CAST(:tenant_id AS uuid),
                    CAST(:model_profile_id AS uuid),
                    'media.image.generate',
                    :input_units,
                    1,
                    0,
                    :latency_ms,
                    'success',
                    CAST(:metadata AS jsonb)
                )
                """
            ),
            {
                **self.tenant_bindings,
                "model_profile_id": model.model_profile_id,
                "input_units": max(len(prompt) // 4, 1),
                "latency_ms": latency_ms,
                "metadata": json.dumps(
                    {
                        "source": "media_tool",
                        "provider_type": model.provider_type,
                        "model_runtime": "mock",
                        "fallback_reason": "python_backend_deterministic_media",
                    }
                ),
            },
        )

    async def finish_media_tool_call(
        self,
        tool_call_id: str,
        output: dict[str, Any],
        latency_ms: int,
    ) -> None:
        await self.session.execute(
            text(
                """
                UPDATE ai_tool_call
                SET status = 'succeeded',
                    output = CAST(:output AS jsonb),
                    cost = 0,
                    latency_ms = :latency_ms,
                    finished_at = now()
                WHERE tenant_id = CAST(:tenant_id AS uuid)
                  AND id = CAST(:tool_call_id AS uuid)
                """
            ),
            {
                **self.tenant_bindings,
                "tool_call_id": tool_call_id,
                "output": json.dumps(output),
                "latency_ms": latency_ms,
            },
        )

    async def media_job_by_id(self, media_job_id: str) -> MediaJobSummary | None:
        result = await self.session.execute(
            text(f"{MEDIA_JOB_SUMMARY_SQL} AND job.id = CAST(:media_job_id AS uuid) LIMIT 1"),
            {**self.tenant_bindings, "media_job_id": media_job_id},
        )
        row = result.mappings().first()
        return _media_job_from_row(row) if row is not None else None

    async def media_asset_preview(self, asset_id: str) -> MediaAssetPreview | None:
        result = await self.session.execute(
            text(
                """
                SELECT mime_type, metadata
                FROM ai_media_asset
                WHERE tenant_id = CAST(:tenant_id AS uuid)
                  AND id = CAST(:asset_id AS uuid)
                LIMIT 1
                """
            ),
            {**self.tenant_bindings, "asset_id": asset_id},
        )
        row = result.mappings().first()
        if row is None:
            return None
        metadata = json_object(row.get("metadata"))
        preview_svg = metadata.get("preview_svg")
        return MediaAssetPreview(
            mime_type=str(row.get("mime_type") or "image/svg+xml"),
            content=str(preview_svg or ""),
        )


CREDENTIAL_SUMMARY_SQL = """
    SELECT
        credential.id::text AS id,
        credential.connector_id::text AS connector_id,
        credential.scope_type,
        credential.scope_id::text AS scope_id,
        credential.auth_type,
        credential.scopes,
        credential.secret_ref::text AS secret_ref,
        secret.masked_value,
        credential.created_at::text AS created_at
    FROM ai_connector_credential credential
    JOIN sys_secret secret ON secret.id = credential.secret_ref
    WHERE credential.tenant_id = CAST(:tenant_id AS uuid)
      AND (:connector_id IS NULL OR credential.connector_id = CAST(:connector_id AS uuid))
"""

MCP_SERVER_SQL = """
    SELECT
        server.id::text AS id,
        server.tenant_id::text AS tenant_id,
        server.name,
        server.endpoint,
        server.secret_ref::text AS secret_ref,
        secret.masked_value AS masked_secret,
        server.enabled,
        COUNT(tool.id) AS tool_count,
        server.created_at::text AS created_at,
        server.updated_at::text AS updated_at
    FROM ai_mcp_server server
    LEFT JOIN sys_secret secret ON secret.id = server.secret_ref
    LEFT JOIN ai_mcp_tool tool ON tool.mcp_server_id = server.id
    WHERE server.tenant_id = CAST(:tenant_id AS uuid)
    GROUP BY server.id, secret.masked_value
    ORDER BY server.updated_at DESC
"""

MCP_SERVER_BY_ID_SQL = """
    SELECT
        server.id::text AS id,
        server.tenant_id::text AS tenant_id,
        server.name,
        server.endpoint,
        server.secret_ref::text AS secret_ref,
        secret.masked_value AS masked_secret,
        server.enabled,
        COUNT(tool.id) AS tool_count,
        server.created_at::text AS created_at,
        server.updated_at::text AS updated_at
    FROM ai_mcp_server server
    LEFT JOIN sys_secret secret ON secret.id = server.secret_ref
    LEFT JOIN ai_mcp_tool tool ON tool.mcp_server_id = server.id
    WHERE server.tenant_id = CAST(:tenant_id AS uuid)
      AND server.id = CAST(:server_id AS uuid)
    GROUP BY server.id, secret.masked_value
    LIMIT 1
"""

MCP_TOOL_SQL = """
    SELECT
        mcp_tool.id::text AS id,
        mcp_tool.mcp_server_id::text AS mcp_server_id,
        server.name AS server_name,
        mcp_tool.name,
        mcp_tool.schema,
        tool.id::text AS tool_registry_id,
        tool.code AS tool_code,
        mcp_tool.discovered_at::text AS discovered_at
    FROM ai_mcp_tool mcp_tool
    JOIN ai_mcp_server server ON server.id = mcp_tool.mcp_server_id
    LEFT JOIN ai_tool tool
      ON tool.tenant_id = server.tenant_id
     AND tool.metadata->>'mcp_tool_id' = mcp_tool.id::text
    WHERE server.tenant_id = CAST(:tenant_id AS uuid)
    ORDER BY mcp_tool.discovered_at DESC
"""

MEDIA_JOB_SUMMARY_SQL = """
    SELECT
        job.id::text AS id,
        job.status,
        job.tool_call_id::text AS tool_call_id,
        tool.code AS tool_code,
        job.model_profile_id::text AS model_profile_id,
        profile.model_name AS model_name,
        job.prompt,
        job.asset_id::text AS asset_id,
        job.cost::text AS cost,
        job.latency_ms,
        job.policy_result,
        job.metadata,
        job.created_at::text AS created_at,
        job.updated_at::text AS updated_at,
        asset.id::text AS media_asset_id,
        asset.media_job_id::text AS media_asset_job_id,
        asset.storage_uri,
        asset.mime_type,
        asset.metadata AS asset_metadata,
        asset.created_at::text AS asset_created_at
    FROM ai_media_job job
    LEFT JOIN ai_tool_call tool_call ON tool_call.id = job.tool_call_id
    LEFT JOIN ai_tool tool ON tool.id = tool_call.tool_id
    LEFT JOIN ai_model_profile profile ON profile.id = job.model_profile_id
    LEFT JOIN ai_media_asset asset ON asset.id = job.asset_id
    WHERE job.tenant_id = CAST(:tenant_id AS uuid)
"""


def _github_summary_from_row(row: Mapping[str, Any]) -> GitHubConnectorSummary:
    return GitHubConnectorSummary(
        id=str(row["id"]),
        code=str(row["code"]),
        provider=str(row["provider"]),
        auth_type=str(row["auth_type"]),
        config_schema=json_object(row.get("config_schema")),
        enabled=bool(row["enabled"]),
        credential_count=int(row["credential_count"]),
        created_at=str(row["created_at"]),
        updated_at=str(row["updated_at"]),
    )


def _feishu_summary_from_row(row: Mapping[str, Any]) -> FeishuConnectorSummary:
    base = _github_summary_from_row(row).model_dump()
    return FeishuConnectorSummary(**base, group_count=int(row["group_count"]))


def _credential_from_row(row: Mapping[str, Any]) -> ConnectorCredentialSummary:
    scopes = row.get("scopes") or []
    return ConnectorCredentialSummary(
        id=str(row["id"]),
        connector_id=str(row["connector_id"]),
        scope_type=str(row["scope_type"]),
        scope_id=_optional_str(row.get("scope_id")),
        auth_type=str(row["auth_type"]),
        scopes=[str(scope) for scope in scopes],
        secret_ref=str(row["secret_ref"]),
        masked_value=str(row["masked_value"]),
        created_at=str(row["created_at"]),
    )


def _mcp_server_from_row(row: Mapping[str, Any]) -> McpServerSummary:
    return McpServerSummary(
        id=str(row["id"]),
        tenant_id=str(row["tenant_id"]),
        name=str(row["name"]),
        endpoint=str(row["endpoint"]),
        secret_ref=_optional_str(row.get("secret_ref")),
        masked_secret=_optional_str(row.get("masked_secret")),
        enabled=bool(row["enabled"]),
        tool_count=int(row["tool_count"]),
        created_at=str(row["created_at"]),
        updated_at=str(row["updated_at"]),
    )


def _mcp_tool_from_row(row: Mapping[str, Any]) -> McpToolSummary:
    return McpToolSummary(
        id=str(row["id"]),
        mcp_server_id=str(row["mcp_server_id"]),
        server_name=str(row["server_name"]),
        name=str(row["name"]),
        schema=json_object(row.get("schema")),
        tool_registry_id=_optional_str(row.get("tool_registry_id")),
        tool_code=_optional_str(row.get("tool_code")),
        discovered_at=str(row["discovered_at"]),
    )


def _mcp_tool_call_context_from_row(row: Mapping[str, Any]) -> McpToolCallContext:
    return McpToolCallContext(
        mcp_tool_id=str(row["mcp_tool_id"]),
        mcp_tool_name=str(row["mcp_tool_name"]),
        server_name=str(row["server_name"]),
        tool_id=str(row["tool_id"]),
        permission_code=str(row["permission_code"]),
        risk_level=str(row["risk_level"]),
        approval_policy=json_object(row.get("approval_policy")),
        output_schema=json_object(row.get("output_schema")),
    )


def _media_tool_from_row(row: Mapping[str, Any]) -> MediaTool:
    return MediaTool(
        id=str(row["id"]),
        code=str(row["code"]),
        name=str(row["name"]),
        permission_code=str(row["permission_code"]),
        risk_level=str(row["risk_level"]),
        approval_policy=json_object(row.get("approval_policy")),
        enabled=bool(row["enabled"]),
    )


def _media_model_route_from_row(row: Mapping[str, Any]) -> MediaModelRoute:
    return MediaModelRoute(
        provider_type=str(row["provider_type"]),
        deployment_id=str(row["deployment_id"]),
        endpoint=str(row["endpoint"]),
        model_profile_id=str(row["model_profile_id"]),
        model_name=str(row["model_name"]),
    )


def _media_job_from_row(row: Mapping[str, Any]) -> MediaJobSummary:
    media_asset_id = row.get("media_asset_id")
    asset = None
    if media_asset_id is not None:
        asset_id = str(media_asset_id)
        asset = MediaAssetSummary(
            id=asset_id,
            media_job_id=_optional_str(row.get("media_asset_job_id")),
            storage_uri=str(row.get("storage_uri") or ""),
            mime_type=_optional_str(row.get("mime_type")),
            preview_url=f"/api/admin/media/assets/{asset_id}/preview",
            metadata=json_object(row.get("asset_metadata")),
            created_at=str(row.get("asset_created_at") or ""),
        )
    return MediaJobSummary(
        id=str(row["id"]),
        status=str(row["status"]),
        tool_call_id=_optional_str(row.get("tool_call_id")),
        tool_code=_optional_str(row.get("tool_code")),
        model_profile_id=_optional_str(row.get("model_profile_id")),
        model_name=_optional_str(row.get("model_name")),
        prompt=_optional_str(row.get("prompt")),
        asset_id=_optional_str(row.get("asset_id")),
        cost=_optional_str(row.get("cost")),
        latency_ms=_optional_int(row.get("latency_ms")),
        policy_result=json_object(row.get("policy_result")),
        metadata=json_object(row.get("metadata")),
        created_at=str(row["created_at"]),
        updated_at=str(row["updated_at"]),
        asset=asset,
    )


def _feishu_group_from_row(row: Mapping[str, Any]) -> FeishuGroupConfig:
    return FeishuGroupConfig(
        id=str(row["id"]),
        connector_id=str(row["connector_id"]),
        name=str(row["name"]),
        chat_id=str(row["chat_id"]),
        message_template=str(row["message_template"]),
        enabled=bool(row["enabled"]),
        metadata=json_object(row.get("metadata")),
        created_at=str(row["created_at"]),
        updated_at=str(row["updated_at"]),
    )


def _mask_secret(value: str) -> str:
    if len(value) <= 8:
        return "*" * max(len(value), 8)
    return f"{value[:2]}********{value[-4:]}"


def _development_ciphertext(value: str) -> bytes:
    return f"NVX1-python-dev:{_mask_secret(value)}".encode("utf-8")


def _optional_str(value: object) -> str | None:
    return str(value) if value is not None else None


def _optional_int(value: object) -> int | None:
    if value is None:
        return None
    if isinstance(value, (str, bytes, int, float, Decimal)):
        return int(value)
    return int(str(value))


def _normalize_code(value: str) -> str:
    normalized = "".join(
        character.lower() if character.isascii() and character.isalnum() else "_"
        for character in value.strip()
    ).strip("_")
    return normalized or "tool"
