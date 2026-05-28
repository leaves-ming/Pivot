from __future__ import annotations

from typing import Annotated, Optional

from fastapi import APIRouter, Depends, Query, Request, Response

from pivot.api.context import TenantContext
from pivot.api.deps import require_any_permission
from pivot.api.envelope import api_envelope
from pivot.api.errors import ApiError
from pivot.application.production import (
    metrics_text,
    production_config_export,
    production_readiness_report,
)
from pivot.domain.production import ProductionReadinessReport
from pivot.infrastructure.repositories.production import ProductionRepository

router = APIRouter()


@router.get("/metrics")
async def metrics(request: Request, tenant_id: Optional[str] = Query(default=None)) -> Response:
    settings = request.app.state.settings
    if not settings.metrics_enabled:
        raise ApiError.permission_denied("metrics endpoint is disabled")
    body = await _metrics_text_for_request(request, tenant_id)
    return Response(
        content=body,
        media_type="text/plain; version=0.0.4",
    )


@router.get(
    "/api/admin/production/readiness",
)
async def admin_production_readiness(
    request: Request,
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("ai:dashboard:view", "ai:delivery:manage")),
    ],
) -> dict[str, object]:
    report = await _production_readiness_for_request(request, context.tenant_id)
    return api_envelope(report.model_dump())


@router.get(
    "/api/admin/production/config-export",
)
async def admin_production_config_export(
    request: Request,
    context: Annotated[TenantContext, Depends(require_any_permission("ai:delivery:manage"))],
) -> dict[str, object]:
    settings = request.app.state.settings
    readiness = await _production_readiness_for_request(request, context.tenant_id)
    export = production_config_export(settings, readiness)
    return api_envelope(export.model_dump())


async def _metrics_text_for_request(request: Request, tenant_id: Optional[str]) -> str:
    settings = request.app.state.settings
    database = request.app.state.database
    if database.session_factory is None:
        return await metrics_text(settings, tenant_id)

    tenant_filter = tenant_id or "00000000-0000-0000-0000-000000000101"
    async with database.session_factory() as session:
        async with session.begin():
            repository = ProductionRepository(session, tenant_filter)
            return await metrics_text(settings, tenant_filter, repository)


async def _production_readiness_for_request(
    request: Request,
    tenant_id: str,
) -> ProductionReadinessReport:
    settings = request.app.state.settings
    database_readiness = await request.app.state.database.readiness()
    schema_readiness = await request.app.state.database.schema_readiness()
    database = request.app.state.database
    if database.session_factory is None:
        return await production_readiness_report(settings, database_readiness, schema_readiness)
    async with database.session_factory() as session:
        async with session.begin():
            repository = ProductionRepository(session, tenant_id)
            return await production_readiness_report(
                settings,
                database_readiness,
                schema_readiness,
                repository,
            )
