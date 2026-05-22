from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request

from pivot import __version__
from pivot.api.context import TENANT_HEADER, USER_HEADER, TenantContext
from pivot.api.deps import require_auth
from pivot.api.envelope import api_envelope
from pivot.application.production import health_response, system_readiness
from pivot.domain.production import FoundationModule, RequestContextResponse, VersionResponse

router = APIRouter()

FOUNDATION_MODULES = [
    "pivot-ai-core",
    "pivot-model",
    "pivot-rag",
    "pivot-agent",
    "pivot-tools",
    "pivot-connectors",
    "pivot-mcp",
    "pivot-plugin",
    "pivot-trigger",
    "pivot-memory",
    "pivot-eval",
]


@router.get("/health")
async def health(request: Request) -> dict[str, object]:
    settings = request.app.state.settings
    database = await request.app.state.database.readiness()
    return api_envelope(health_response(settings, database).model_dump())


@router.get("/api/system/health")
async def api_system_health(request: Request) -> dict[str, object]:
    settings = request.app.state.settings
    database = await request.app.state.database.readiness()
    schema = await request.app.state.database.schema_readiness()
    return api_envelope(system_readiness(settings, database, schema).model_dump())


@router.get("/api/context")
async def request_context(
    context: Annotated[TenantContext, Depends(require_auth)],
) -> dict[str, object]:
    return api_envelope(
        RequestContextResponse(
            tenant_id=context.tenant_id,
            user_id=context.user_id,
            role_codes=context.role_codes,
            tenant_header=TENANT_HEADER,
            user_header=USER_HEADER,
        ).model_dump()
    )


@router.get("/api/version")
async def version() -> dict[str, object]:
    return api_envelope(
        VersionResponse(
            service="pivot-backend",
            version=__version__,
            foundation_modules=FOUNDATION_MODULES,
        ).model_dump()
    )


@router.get("/api/ai/foundation/modules")
async def foundation_modules() -> dict[str, object]:
    return api_envelope(
        [FoundationModule(name=name, status="skeleton").model_dump() for name in FOUNDATION_MODULES]
    )


@router.post("/api/ai/runs/mock")
async def create_mock_run(
    context: Annotated[TenantContext, Depends(require_auth)],
) -> dict[str, object]:
    return api_envelope(
        {
            "id": "python-mock-run",
            "tenant_id": context.tenant_id,
            "run_type": "rag",
            "status": "created",
            "steps": [],
            "events": [],
        }
    )


@router.get("/api/ai/models/route-preview")
async def model_route_preview(
    context: Annotated[TenantContext, Depends(require_auth)],
) -> dict[str, object]:
    return api_envelope(
        {
            "tenant": {
                "tenant_id": context.tenant_id,
                "user_id": context.user_id,
                "roles": context.role_codes,
            },
            "task": "rag.answer",
            "kind": "Llm",
        }
    )
