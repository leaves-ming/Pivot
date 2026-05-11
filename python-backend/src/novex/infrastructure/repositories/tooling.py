from __future__ import annotations

import json
from typing import Any, Mapping

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from pivot.domain.tooling import ToolCallSummary, ToolSummary
from pivot.infrastructure.repositories.base import Repository, json_object

TOOL_SUMMARY_SQL = """
    SELECT
        tool.id::text AS id,
        tool.code,
        tool.name,
        tool.description,
        tool.tool_type,
        tool.input_schema,
        tool.output_schema,
        tool.permission_code,
        tool.risk_level,
        tool.approval_policy,
        tool.timeout_seconds,
        tool.metadata,
        tool.enabled,
        tool.created_at::text AS created_at,
        tool.updated_at::text AS updated_at
    FROM ai_tool tool
    WHERE (tool.tenant_id = CAST(:tenant_id AS uuid) OR tool.tenant_id IS NULL)
"""

TOOL_CALL_SUMMARY_SQL = """
    SELECT
        tool_call.id::text AS id,
        tool_call.tenant_id::text AS tenant_id,
        tool_call.tool_id::text AS tool_id,
        tool.code AS tool_code,
        tool.name AS tool_name,
        tool_call.status,
        tool_call.input,
        tool_call.output,
        tool_call.risk_result,
        tool_call.approved_by::text AS approved_by,
        tool_call.cost::text AS cost,
        tool_call.latency_ms,
        tool_call.error_message,
        tool_call.metadata,
        tool_call.created_at::text AS created_at,
        tool_call.finished_at::text AS finished_at
    FROM ai_tool_call tool_call
    JOIN ai_tool tool ON tool.id = tool_call.tool_id
    WHERE tool_call.tenant_id = CAST(:tenant_id AS uuid)
"""


class ToolingRepository(Repository):
    def __init__(self, session: AsyncSession, tenant_id: str) -> None:
        super().__init__(session, tenant_id)

    async def list_tools(self) -> list[ToolSummary]:
        result = await self.session.execute(
            text(
                f"""
                {TOOL_SUMMARY_SQL}
                ORDER BY tool.code ASC
                """
            ),
            self.tenant_bindings,
        )
        return [_tool_from_row(row) for row in result.mappings().all()]

    async def tool_by_id(self, tool_id: str) -> ToolSummary | None:
        result = await self.session.execute(
            text(
                f"""
                {TOOL_SUMMARY_SQL}
                  AND tool.id = CAST(:tool_id AS uuid)
                LIMIT 1
                """
            ),
            {**self.tenant_bindings, "tool_id": tool_id},
        )
        row = result.mappings().first()
        return _tool_from_row(row) if row is not None else None

    async def tool_by_code(self, tool_code: str) -> ToolSummary | None:
        result = await self.session.execute(
            text(
                f"""
                {TOOL_SUMMARY_SQL}
                  AND tool.code = :tool_code
                LIMIT 1
                """
            ),
            {**self.tenant_bindings, "tool_code": tool_code},
        )
        row = result.mappings().first()
        return _tool_from_row(row) if row is not None else None

    async def create_tool(
        self,
        *,
        code: str,
        name: str,
        description: str | None,
        tool_type: str,
        input_schema: dict[str, Any],
        output_schema: dict[str, Any],
        permission_code: str,
        risk_level: str,
        approval_policy: dict[str, Any],
        timeout_seconds: int,
        metadata: dict[str, Any],
        enabled: bool,
    ) -> ToolSummary:
        result = await self.session.execute(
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
                    :tool_type,
                    CAST(:input_schema AS jsonb),
                    CAST(:output_schema AS jsonb),
                    :permission_code,
                    :risk_level,
                    CAST(:approval_policy AS jsonb),
                    :timeout_seconds,
                    CAST(:metadata AS jsonb),
                    :enabled
                )
                ON CONFLICT (tenant_id, code)
                DO UPDATE SET
                    name = EXCLUDED.name,
                    description = EXCLUDED.description,
                    tool_type = EXCLUDED.tool_type,
                    input_schema = EXCLUDED.input_schema,
                    output_schema = EXCLUDED.output_schema,
                    permission_code = EXCLUDED.permission_code,
                    risk_level = EXCLUDED.risk_level,
                    approval_policy = EXCLUDED.approval_policy,
                    timeout_seconds = EXCLUDED.timeout_seconds,
                    metadata = EXCLUDED.metadata,
                    enabled = EXCLUDED.enabled,
                    updated_at = now()
                RETURNING id::text
                """
            ),
            {
                **self.tenant_bindings,
                "code": code,
                "name": name,
                "description": description,
                "tool_type": tool_type,
                "input_schema": json.dumps(input_schema),
                "output_schema": json.dumps(output_schema),
                "permission_code": permission_code,
                "risk_level": risk_level,
                "approval_policy": json.dumps(approval_policy),
                "timeout_seconds": timeout_seconds,
                "metadata": json.dumps(metadata),
                "enabled": enabled,
            },
        )
        tool_id = result.scalar_one_or_none()
        if tool_id is None:
            raise ValueError("tool insert did not return id")
        tool = await self.tool_by_id(str(tool_id))
        if tool is None:
            raise ValueError("tool insert returned an unreadable id")
        return tool

    async def update_tool(
        self,
        *,
        tool_id: str,
        name: str | None,
        description: str | None,
        tool_type: str | None,
        input_schema: dict[str, Any] | None,
        output_schema: dict[str, Any] | None,
        permission_code: str | None,
        risk_level: str | None,
        approval_policy: dict[str, Any] | None,
        timeout_seconds: int | None,
        metadata: dict[str, Any] | None,
        enabled: bool | None,
    ) -> str | None:
        result = await self.session.execute(
            text(
                """
                UPDATE ai_tool
                SET name = COALESCE(:name, name),
                    description = COALESCE(:description, description),
                    tool_type = COALESCE(:tool_type, tool_type),
                    input_schema = COALESCE(CAST(:input_schema AS jsonb), input_schema),
                    output_schema = COALESCE(CAST(:output_schema AS jsonb), output_schema),
                    permission_code = COALESCE(:permission_code, permission_code),
                    risk_level = COALESCE(:risk_level, risk_level),
                    approval_policy = COALESCE(CAST(:approval_policy AS jsonb), approval_policy),
                    timeout_seconds = COALESCE(:timeout_seconds, timeout_seconds),
                    metadata = COALESCE(CAST(:metadata AS jsonb), metadata),
                    enabled = COALESCE(:enabled, enabled),
                    updated_at = now()
                WHERE tenant_id = CAST(:tenant_id AS uuid)
                  AND id = CAST(:tool_id AS uuid)
                RETURNING id::text
                """
            ),
            {
                **self.tenant_bindings,
                "tool_id": tool_id,
                "name": name,
                "description": description,
                "tool_type": tool_type,
                "input_schema": json.dumps(input_schema) if input_schema is not None else None,
                "output_schema": json.dumps(output_schema) if output_schema is not None else None,
                "permission_code": permission_code,
                "risk_level": risk_level,
                "approval_policy": (
                    json.dumps(approval_policy) if approval_policy is not None else None
                ),
                "timeout_seconds": timeout_seconds,
                "metadata": json.dumps(metadata) if metadata is not None else None,
                "enabled": enabled,
            },
        )
        value = result.scalar_one_or_none()
        return str(value) if value is not None else None

    async def enable_tool(self, tool_id: str, enabled: bool) -> str | None:
        result = await self.session.execute(
            text(
                """
                UPDATE ai_tool
                SET enabled = :enabled,
                    updated_at = now()
                WHERE tenant_id = CAST(:tenant_id AS uuid)
                  AND id = CAST(:tool_id AS uuid)
                RETURNING id::text
                """
            ),
            {**self.tenant_bindings, "tool_id": tool_id, "enabled": enabled},
        )
        value = result.scalar_one_or_none()
        return str(value) if value is not None else None

    async def list_tool_calls(self) -> list[ToolCallSummary]:
        result = await self.session.execute(
            text(
                f"""
                {TOOL_CALL_SUMMARY_SQL}
                ORDER BY tool_call.created_at DESC
                LIMIT 100
                """
            ),
            self.tenant_bindings,
        )
        rows = result.mappings().all()
        guard = self.require_tenant_guard()
        for row in rows:
            guard.assert_row(row)
        return [_tool_call_from_row(row) for row in rows]

    async def insert_tool_call(
        self,
        *,
        tool_id: str,
        status: str,
        input: dict[str, Any],
        output: dict[str, Any],
        risk_result: dict[str, Any],
        approved_by: str | None,
        cost: str | None,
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
                    CAST(:cost AS numeric),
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
                "cost": cost,
                "latency_ms": latency_ms,
                "error_message": error_message,
                "metadata": json.dumps(metadata),
            },
        )
        value = result.scalar_one_or_none()
        if value is None:
            raise ValueError("tool call insert did not return id")
        return str(value)

    async def tool_call_by_id(self, tool_call_id: str) -> ToolCallSummary | None:
        result = await self.session.execute(
            text(
                f"""
                {TOOL_CALL_SUMMARY_SQL}
                  AND tool_call.id = CAST(:tool_call_id AS uuid)
                LIMIT 1
                """
            ),
            {**self.tenant_bindings, "tool_call_id": tool_call_id},
        )
        row = result.mappings().first()
        return _tool_call_from_row(row) if row is not None else None


def _tool_from_row(row: Mapping[str, Any]) -> ToolSummary:
    return ToolSummary(
        id=str(row["id"]),
        code=str(row["code"]),
        name=str(row["name"]),
        description=_optional_str(row.get("description")),
        tool_type=str(row["tool_type"]),
        input_schema=json_object(row.get("input_schema")),
        output_schema=json_object(row.get("output_schema")),
        permission_code=str(row["permission_code"]),
        risk_level=str(row["risk_level"]),
        approval_policy=json_object(row.get("approval_policy")),
        timeout_seconds=int(row["timeout_seconds"]),
        metadata=json_object(row.get("metadata")),
        enabled=bool(row["enabled"]),
        created_at=str(row["created_at"]),
        updated_at=str(row["updated_at"]),
    )


def _tool_call_from_row(row: Mapping[str, Any]) -> ToolCallSummary:
    return ToolCallSummary(
        id=str(row["id"]),
        tool_id=str(row["tool_id"]),
        tool_code=str(row["tool_code"]),
        tool_name=str(row["tool_name"]),
        status=str(row["status"]),
        input=json_object(row.get("input")),
        output=json_object(row.get("output")),
        risk_result=json_object(row.get("risk_result")),
        approved_by=_optional_str(row.get("approved_by")),
        cost=_optional_str(row.get("cost")),
        latency_ms=_optional_int(row.get("latency_ms")),
        error_message=_optional_str(row.get("error_message")),
        metadata=json_object(row.get("metadata")),
        created_at=str(row["created_at"]),
        finished_at=_optional_str(row.get("finished_at")),
    )


def _optional_str(value: object) -> str | None:
    return None if value is None else str(value)


def _optional_int(value: object) -> int | None:
    if value is None:
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, (str, bytes, bytearray, float)):
        return int(value)
    raise ValueError("expected integer-compatible value")
