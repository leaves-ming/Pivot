from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from pivot.api.context import TenantContext
from pivot.api.deps import request_transaction, require_any_permission
from pivot.api.envelope import api_envelope
from pivot.application.audit import AuditApplicationService
from pivot.application.delivery import DeliveryApplicationService
from pivot.domain.audit import AuditEvent, AuditOutcome
from pivot.domain.delivery import (
    ApplyTemplateRequest,
    ImportTemplateRequest,
    RunTemplateSmokeRequest,
)
from pivot.infrastructure.repositories.audit import AuditRepository
from pivot.infrastructure.repositories.delivery import DeliveryRepository

router = APIRouter()


@router.get("/api/admin/delivery/templates")
async def admin_delivery_templates(
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("ai:delivery:manage")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    service = DeliveryApplicationService(DeliveryRepository(session, context.tenant_id))
    templates = await service.list_templates()
    return api_envelope([template.model_dump() for template in templates])


@router.post("/api/admin/delivery/templates")
async def admin_import_delivery_template(
    request: Request,
    import_request: ImportTemplateRequest,
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("ai:delivery:manage")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    service = DeliveryApplicationService(DeliveryRepository(session, context.tenant_id))
    template = await service.import_template(import_request)
    await _record_audit(
        request,
        session,
        context,
        action="ai.delivery.template.import",
        resource_type="ai_template",
        resource_id=template.id,
    )
    return api_envelope(template.model_dump())


@router.get("/api/admin/delivery/templates/{template_id}/validate")
async def admin_validate_delivery_template(
    template_id: str,
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("ai:delivery:manage")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    service = DeliveryApplicationService(DeliveryRepository(session, context.tenant_id))
    validation = await service.validate_template(template_id)
    return api_envelope(validation.model_dump())


@router.post("/api/admin/delivery/templates/{template_id}/dry-run")
async def admin_dry_run_delivery_template(
    template_id: str,
    apply_request: ApplyTemplateRequest,
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("ai:delivery:manage")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    apply_request.template_id = template_id
    service = DeliveryApplicationService(DeliveryRepository(session, context.tenant_id))
    response = await service.dry_run(
        tenant_id=context.tenant_id,
        user_id=context.user_id,
        request=apply_request,
    )
    return api_envelope(response.model_dump())


@router.post("/api/admin/delivery/templates/{template_id}/apply")
async def admin_apply_delivery_template(
    request: Request,
    template_id: str,
    apply_request: ApplyTemplateRequest,
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("ai:delivery:manage")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    apply_request.template_id = template_id
    service = DeliveryApplicationService(DeliveryRepository(session, context.tenant_id))
    response = await service.apply(
        tenant_id=context.tenant_id,
        user_id=context.user_id,
        request=apply_request,
    )
    await _record_audit(
        request,
        session,
        context,
        action="ai.delivery.template.apply",
        resource_type="ai_delivery_apply",
        resource_id=response.apply.id,
    )
    return api_envelope(response.model_dump())


@router.get("/api/admin/delivery/applies")
async def admin_delivery_applies(
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("ai:delivery:manage")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    service = DeliveryApplicationService(DeliveryRepository(session, context.tenant_id))
    applies = await service.list_applies()
    return api_envelope([apply.model_dump() for apply in applies])


@router.get("/api/admin/delivery/smoke-runs")
async def admin_delivery_smoke_runs(
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("ai:delivery:manage")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    service = DeliveryApplicationService(DeliveryRepository(session, context.tenant_id))
    runs = await service.list_smoke_runs()
    return api_envelope([run.model_dump() for run in runs])


@router.post("/api/admin/delivery/smoke-runs")
async def admin_run_delivery_smoke(
    smoke_request: RunTemplateSmokeRequest,
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("ai:delivery:manage")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, object]:
    service = DeliveryApplicationService(DeliveryRepository(session, context.tenant_id))
    smoke = await service.run_smoke(
        tenant_id=context.tenant_id,
        user_id=context.user_id,
        request=smoke_request,
    )
    return api_envelope(smoke.model_dump())


async def _record_audit(
    request: Request,
    session: AsyncSession,
    context: TenantContext,
    *,
    action: str,
    resource_type: str,
    resource_id: str,
) -> None:
    await AuditApplicationService(AuditRepository(session)).record(
        AuditEvent(
            tenant_id=context.tenant_id,
            actor_user_id=context.user_id,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            outcome=AuditOutcome.SUCCESS,
            request_id=getattr(request.state, "request_id", None),
        )
    )
