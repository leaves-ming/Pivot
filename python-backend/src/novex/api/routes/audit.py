from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from pivot.api.context import TenantContext
from pivot.api.deps import request_transaction, require_any_permission
from pivot.api.envelope import api_envelope
from pivot.api.errors import ApiError
from pivot.application.audit import AuditApplicationService, AuditEventNotFoundError
from pivot.infrastructure.repositories.audit import AuditRepository

router = APIRouter()


@router.get("/api/admin/audit/events")
async def admin_audit_events(
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("ai:dashboard:view")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
    action: str | None = Query(default=None),
    resource_type: str | None = Query(default=None),
    resource_id: str | None = Query(default=None),
    outcome: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> dict[str, Any]:
    events = await AuditApplicationService(AuditRepository(session, context.tenant_id)).list_events(
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        outcome=outcome,
        limit=limit,
        offset=offset,
    )
    return api_envelope([event.model_dump() for event in events])


@router.get("/api/admin/audit/events/{event_id}")
async def admin_audit_event(
    event_id: str,
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("ai:dashboard:view")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, Any]:
    try:
        event = await AuditApplicationService(
            AuditRepository(session, context.tenant_id)
        ).event_by_id(event_id)
    except AuditEventNotFoundError:
        raise ApiError.not_found("not_found", "audit event")  # noqa: B904
    return api_envelope(event.model_dump())
