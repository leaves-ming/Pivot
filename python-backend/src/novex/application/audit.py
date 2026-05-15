from __future__ import annotations

from pivot.domain.audit import AuditEvent, AuditLogEntry
from pivot.infrastructure.repositories.audit import AuditRepository


class AuditEventNotFoundError(Exception):
    pass


class AuditApplicationService:
    def __init__(self, repository: AuditRepository) -> None:
        self.repository = repository

    async def record(self, event: AuditEvent) -> None:
        await self.repository.record(event)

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
        return await self.repository.list_events(
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            outcome=outcome,
            limit=limit,
            offset=offset,
        )

    async def event_by_id(self, event_id: str) -> AuditLogEntry:
        event = await self.repository.event_by_id(event_id)
        if event is None:
            raise AuditEventNotFoundError(event_id)
        return event
