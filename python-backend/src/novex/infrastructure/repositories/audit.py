from __future__ import annotations

import json
from typing import Any, Mapping

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from pivot.domain.audit import AuditEvent, AuditLogEntry
from pivot.infrastructure.repositories.base import Repository, json_object, page_from_params


class AuditRepository(Repository):
    def __init__(self, session: AsyncSession, tenant_id: str | None = None) -> None:
        super().__init__(session, tenant_id)

    async def record(self, event: AuditEvent) -> None:
        await self.session.execute(
            text(
                """
                INSERT INTO sys_audit_log (
                    tenant_id,
                    actor_user_id,
                    action,
                    resource_type,
                    resource_id,
                    outcome,
                    request_id,
                    trace_id,
                    metadata
                )
                VALUES (
                    CAST(:tenant_id AS uuid),
                    CAST(:actor_user_id AS uuid),
                    :action,
                    :resource_type,
                    CAST(:resource_id AS uuid),
                    :outcome,
                    :request_id,
                    :trace_id,
                    CAST(:metadata AS jsonb)
                )
                """
            ),
            {
                "tenant_id": event.tenant_id,
                "actor_user_id": event.actor_user_id,
                "action": event.action,
                "resource_type": event.resource_type,
                "resource_id": event.resource_id,
                "outcome": event.outcome.value,
                "request_id": event.request_id,
                "trace_id": event.trace_id,
                "metadata": json.dumps(event.metadata),
            },
        )

    async def list_events(
        self,
        *,
        action: str | None = None,
        resource_type: str | None = None,
        resource_id: str | None = None,
        outcome: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[AuditLogEntry]:
        self.require_tenant_guard()
        page = page_from_params(limit, offset)
        result = await self.session.execute(
            text(
                """
                SELECT
                    id::text AS id,
                    tenant_id::text AS tenant_id,
                    actor_user_id::text AS actor_user_id,
                    actor_type,
                    action,
                    resource_type,
                    resource_id::text AS resource_id,
                    outcome,
                    request_id,
                    trace_id,
                    metadata,
                    created_at::text AS created_at
                FROM sys_audit_log
                WHERE tenant_id = CAST(:tenant_id AS uuid)
                  AND (:action IS NULL OR action = :action)
                  AND (:resource_type IS NULL OR resource_type = :resource_type)
                  AND (:resource_id IS NULL OR resource_id = CAST(:resource_id AS uuid))
                  AND (:outcome IS NULL OR outcome = :outcome)
                ORDER BY created_at DESC
                LIMIT :limit OFFSET :offset
                """
            ),
            {
                **self.tenant_bindings,
                "action": action,
                "resource_type": resource_type,
                "resource_id": resource_id,
                "outcome": outcome,
                "limit": page.limit,
                "offset": page.offset,
            },
        )
        return [_entry_from_row(row) for row in result.mappings().all()]

    async def event_by_id(self, event_id: str) -> AuditLogEntry | None:
        self.require_tenant_guard()
        result = await self.session.execute(
            text(
                """
                SELECT
                    id::text AS id,
                    tenant_id::text AS tenant_id,
                    actor_user_id::text AS actor_user_id,
                    actor_type,
                    action,
                    resource_type,
                    resource_id::text AS resource_id,
                    outcome,
                    request_id,
                    trace_id,
                    metadata,
                    created_at::text AS created_at
                FROM sys_audit_log
                WHERE tenant_id = CAST(:tenant_id AS uuid)
                  AND id = CAST(:event_id AS uuid)
                LIMIT 1
                """
            ),
            {**self.tenant_bindings, "event_id": event_id},
        )
        row = result.mappings().first()
        return _entry_from_row(row) if row is not None else None


def _entry_from_row(row: Mapping[str, Any]) -> AuditLogEntry:
    return AuditLogEntry(
        id=str(row["id"]),
        tenant_id=_optional_str(row.get("tenant_id")),
        actor_user_id=_optional_str(row.get("actor_user_id")),
        actor_type=str(row["actor_type"]),
        action=str(row["action"]),
        resource_type=_optional_str(row.get("resource_type")),
        resource_id=_optional_str(row.get("resource_id")),
        outcome=str(row["outcome"]),
        request_id=_optional_str(row.get("request_id")),
        trace_id=_optional_str(row.get("trace_id")),
        metadata=json_object(row.get("metadata")),
        created_at=str(row["created_at"]),
    )


def _optional_str(value: object) -> str | None:
    return str(value) if value is not None else None
