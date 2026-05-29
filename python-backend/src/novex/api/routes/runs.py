from __future__ import annotations

from typing import Annotated, Any, cast

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from pivot.api.context import TenantContext
from pivot.api.deps import request_transaction, require_any_permission
from pivot.api.envelope import api_envelope
from pivot.api.errors import ApiError
from pivot.application.audit import AuditApplicationService
from pivot.application.run_graph import RunGraphApplicationService
from pivot.domain.audit import AuditEvent, AuditOutcome
from pivot.domain.run_graph import CreateEvalCaptureRequest, CreateTraceReplayRequest
from pivot.infrastructure.repositories.audit import AuditRepository
from pivot.infrastructure.repositories.run_graph import RunGraphRepository

router = APIRouter()


@router.get("/api/admin/runs")
async def admin_runs(
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("ai:runs:view")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, Any]:
    runs = await RunGraphApplicationService(
        RunGraphRepository(session, context.tenant_id)
    ).list_runs()
    return cast(dict[str, Any], api_envelope([run.model_dump() for run in runs]))


@router.post("/api/admin/runs/graph/mock")
async def admin_run_graph_mock(
    request: Request,
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("ai:runs:view")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, Any]:
    graph = await RunGraphApplicationService(
        RunGraphRepository(session, context.tenant_id)
    ).run_mock_graph_flow(context.user_id)
    await AuditApplicationService(AuditRepository(session)).record(
        AuditEvent(
            tenant_id=context.tenant_id,
            actor_user_id=context.user_id,
            action="ai.run_graph.mock",
            resource_type="ai_run",
            resource_id=graph.run.id,
            outcome=AuditOutcome.SUCCESS,
            request_id=getattr(request.state, "request_id", None),
            trace_id=graph.run.trace_id,
        )
    )
    return cast(dict[str, Any], api_envelope(graph.model_dump()))


@router.get("/api/admin/runs/{run_id}/graph")
async def admin_run_graph(
    request: Request,
    run_id: str,
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("ai:runs:view")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, Any]:
    graph = await RunGraphApplicationService(
        RunGraphRepository(session, context.tenant_id)
    ).get_run_graph(run_id)
    if graph is None:
        raise ApiError.not_found("run_graph_not_found", "run graph was not found")
    await AuditApplicationService(AuditRepository(session)).record(
        AuditEvent(
            tenant_id=context.tenant_id,
            actor_user_id=context.user_id,
            action="ai.run_graph.query",
            resource_type="ai_run",
            resource_id=graph.run.id,
            outcome=AuditOutcome.SUCCESS,
            request_id=getattr(request.state, "request_id", None),
            trace_id=graph.run.trace_id,
        )
    )
    return cast(dict[str, Any], api_envelope(graph.model_dump()))


@router.get("/api/admin/runs/trace-bundles")
async def admin_trace_bundles(
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("ai:runs:view")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, Any]:
    bundles = await RunGraphApplicationService(
        RunGraphRepository(session, context.tenant_id)
    ).list_trace_bundles()
    return cast(dict[str, Any], api_envelope([bundle.model_dump() for bundle in bundles]))


@router.post("/api/admin/runs/{run_id}/trace-bundle")
async def admin_capture_trace_bundle(
    request: Request,
    run_id: str,
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("ai:runs:view")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, Any]:
    service = RunGraphApplicationService(RunGraphRepository(session, context.tenant_id))
    bundle = await service.capture_trace_bundle(context.user_id, run_id)

    await AuditApplicationService(AuditRepository(session)).record(
        AuditEvent(
            tenant_id=context.tenant_id,
            actor_user_id=context.user_id,
            action="ai.trace_bundle.capture",
            resource_type="ai_trace_bundle",
            resource_id=bundle.id,
            outcome=AuditOutcome.SUCCESS,
            request_id=getattr(request.state, "request_id", None),
            trace_id=bundle.trace_id,
        )
    )
    return cast(dict[str, Any], api_envelope(bundle.model_dump()))


@router.get("/api/admin/runs/trace-bundles/{bundle_id}")
async def admin_trace_bundle(
    bundle_id: str,
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("ai:runs:view")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, Any]:
    bundle = await RunGraphApplicationService(
        RunGraphRepository(session, context.tenant_id)
    ).get_trace_bundle(bundle_id)
    return cast(dict[str, Any], api_envelope(bundle.model_dump()))


@router.post("/api/admin/runs/trace-bundles/{bundle_id}/replays")
async def admin_create_trace_replay(
    request: Request,
    bundle_id: str,
    replay_request: CreateTraceReplayRequest,
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("ai:runs:view")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, Any]:
    service = RunGraphApplicationService(RunGraphRepository(session, context.tenant_id))
    replay = await service.create_trace_replay(
        user_id=context.user_id,
        bundle_id=bundle_id,
        request=replay_request,
    )

    await AuditApplicationService(AuditRepository(session)).record(
        AuditEvent(
            tenant_id=context.tenant_id,
            actor_user_id=context.user_id,
            action="ai.trace_replay.create",
            resource_type="ai_trace_replay",
            resource_id=replay.id,
            outcome=AuditOutcome.SUCCESS,
            request_id=getattr(request.state, "request_id", None),
        )
    )
    return cast(dict[str, Any], api_envelope(replay.model_dump()))


@router.post("/api/admin/runs/trace-bundles/{bundle_id}/eval-captures")
async def admin_create_eval_capture(
    request: Request,
    bundle_id: str,
    capture_request: CreateEvalCaptureRequest,
    context: Annotated[
        TenantContext,
        Depends(require_any_permission("ai:runs:view")),
    ],
    session: Annotated[AsyncSession, Depends(request_transaction)],
) -> dict[str, Any]:
    service = RunGraphApplicationService(RunGraphRepository(session, context.tenant_id))
    capture = await service.create_eval_capture(
        user_id=context.user_id,
        bundle_id=bundle_id,
        request=capture_request,
    )

    await AuditApplicationService(AuditRepository(session)).record(
        AuditEvent(
            tenant_id=context.tenant_id,
            actor_user_id=context.user_id,
            action="ai.eval_capture.create",
            resource_type="ai_eval_capture",
            resource_id=capture.id,
            outcome=AuditOutcome.SUCCESS,
            request_id=getattr(request.state, "request_id", None),
        )
    )
    return cast(dict[str, Any], api_envelope(capture.model_dump()))
