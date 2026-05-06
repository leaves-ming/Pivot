from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from pivot import __version__
from pivot.api.errors import ApiError, api_error_handler, validation_error_handler
from pivot.api.middleware import DevCorsMiddleware, RequestContextMiddleware
from pivot.api.routes import (
    agent,
    audit,
    connectors,
    delivery,
    eval,
    identity,
    knowledge,
    models,
    production,
    runs,
    smoke,
    system,
    tenants,
    tooling,
    training,
    workers,
)
from pivot.application.agent import AgentInvalidRequestError, AgentNotFoundError
from pivot.application.connectors import (
    ConnectorCredentialNotBoundError,
    ConnectorInvalidRequestError,
    ConnectorNotFoundError,
    McpInvalidRequestError,
    McpNotFoundError,
    MediaInvalidRequestError,
    MediaNotFoundError,
)
from pivot.application.delivery import DeliveryInvalidRequestError, DeliveryNotFoundError
from pivot.application.model import ModelRouteNotFoundError
from pivot.application.run_graph import InvalidTraceRequestError, RunGraphNotFoundError
from pivot.application.tooling import ToolingInvalidRequestError, ToolingNotFoundError
from pivot.infrastructure.db import Database
from pivot.infrastructure.observability import configure_logging
from pivot.settings import Settings, get_settings


def create_app(settings: Optional[Settings] = None) -> FastAPI:
    app_settings = settings or get_settings()
    configure_logging(app_settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        await app.state.database.start()
        app.state.startup_schema_readiness = await app.state.database.schema_readiness()
        try:
            yield
        finally:
            await app.state.database.stop()

    app = FastAPI(title="Pivot Python Backend", version=__version__, lifespan=lifespan)
    app.state.settings = app_settings
    app.state.database = Database(app_settings)

    async def api_error_adapter(request: Request, error: Exception) -> JSONResponse:
        if isinstance(error, ApiError):
            return await api_error_handler(request, error)
        raise error

    async def validation_error_adapter(request: Request, error: Exception) -> JSONResponse:
        if isinstance(error, RequestValidationError):
            return await validation_error_handler(request, error)
        raise error

    async def run_graph_not_found_adapter(request: Request, _error: Exception) -> JSONResponse:
        return await api_error_handler(
            request,
            ApiError.not_found("run_graph_not_found", "run graph was not found"),
        )

    async def invalid_trace_request_adapter(request: Request, error: Exception) -> JSONResponse:
        return await api_error_handler(
            request,
            ApiError.bad_request("invalid_trace_request", str(error)),
        )

    async def agent_not_found_adapter(request: Request, error: Exception) -> JSONResponse:
        resource = error.resource if isinstance(error, AgentNotFoundError) else "agent resource"
        return await api_error_handler(
            request,
            ApiError.not_found("agent_not_found", f"{resource} was not found"),
        )

    async def invalid_agent_request_adapter(request: Request, error: Exception) -> JSONResponse:
        return await api_error_handler(
            request,
            ApiError.bad_request("invalid_agent_request", str(error)),
        )

    async def delivery_not_found_adapter(request: Request, error: Exception) -> JSONResponse:
        resource = (
            error.resource if isinstance(error, DeliveryNotFoundError) else "delivery resource"
        )
        return await api_error_handler(
            request,
            ApiError.not_found("delivery_not_found", f"{resource} was not found"),
        )

    async def invalid_delivery_request_adapter(request: Request, error: Exception) -> JSONResponse:
        return await api_error_handler(
            request,
            ApiError.bad_request("invalid_delivery_request", str(error)),
        )

    async def tooling_not_found_adapter(request: Request, error: Exception) -> JSONResponse:
        resource = error.resource if isinstance(error, ToolingNotFoundError) else "tool resource"
        return await api_error_handler(
            request,
            ApiError.not_found("tool_registry_not_found", f"{resource} was not found"),
        )

    async def invalid_tooling_request_adapter(request: Request, error: Exception) -> JSONResponse:
        return await api_error_handler(
            request,
            ApiError.bad_request("invalid_tool_request", str(error)),
        )

    async def model_route_not_found_adapter(request: Request, _error: Exception) -> JSONResponse:
        return await api_error_handler(
            request,
            ApiError.not_found("model_route_not_found", "model route was not found"),
        )

    async def connector_not_found_adapter(request: Request, error: Exception) -> JSONResponse:
        resource = error.resource if isinstance(error, ConnectorNotFoundError) else "connector"
        return await api_error_handler(
            request,
            ApiError.not_found("connector_not_found", f"{resource} was not found"),
        )

    async def connector_credential_not_bound_adapter(
        request: Request,
        _error: Exception,
    ) -> JSONResponse:
        return await api_error_handler(
            request,
            ApiError.bad_request(
                "connector_credential_not_bound",
                "connector credential is not bound",
            ),
        )

    async def invalid_connector_request_adapter(
        request: Request,
        error: Exception,
    ) -> JSONResponse:
        return await api_error_handler(
            request,
            ApiError.bad_request("invalid_connector_request", str(error)),
        )

    async def mcp_not_found_adapter(request: Request, error: Exception) -> JSONResponse:
        resource = error.resource if isinstance(error, McpNotFoundError) else "MCP resource"
        return await api_error_handler(
            request,
            ApiError.not_found("mcp_not_found", f"{resource} was not found"),
        )

    async def invalid_mcp_request_adapter(request: Request, error: Exception) -> JSONResponse:
        return await api_error_handler(
            request,
            ApiError.bad_request("invalid_mcp_request", str(error)),
        )

    async def media_not_found_adapter(request: Request, error: Exception) -> JSONResponse:
        resource = error.resource if isinstance(error, MediaNotFoundError) else "media resource"
        return await api_error_handler(
            request,
            ApiError.not_found("media_not_found", f"{resource} was not found"),
        )

    async def invalid_media_request_adapter(request: Request, error: Exception) -> JSONResponse:
        return await api_error_handler(
            request,
            ApiError.bad_request("invalid_media_request", str(error)),
        )

    app.add_exception_handler(ApiError, api_error_adapter)
    app.add_exception_handler(RequestValidationError, validation_error_adapter)
    app.add_exception_handler(RunGraphNotFoundError, run_graph_not_found_adapter)
    app.add_exception_handler(InvalidTraceRequestError, invalid_trace_request_adapter)
    app.add_exception_handler(AgentNotFoundError, agent_not_found_adapter)
    app.add_exception_handler(AgentInvalidRequestError, invalid_agent_request_adapter)
    app.add_exception_handler(DeliveryNotFoundError, delivery_not_found_adapter)
    app.add_exception_handler(DeliveryInvalidRequestError, invalid_delivery_request_adapter)
    app.add_exception_handler(ToolingNotFoundError, tooling_not_found_adapter)
    app.add_exception_handler(ToolingInvalidRequestError, invalid_tooling_request_adapter)
    app.add_exception_handler(ModelRouteNotFoundError, model_route_not_found_adapter)
    app.add_exception_handler(ConnectorNotFoundError, connector_not_found_adapter)
    app.add_exception_handler(
        ConnectorCredentialNotBoundError,
        connector_credential_not_bound_adapter,
    )
    app.add_exception_handler(ConnectorInvalidRequestError, invalid_connector_request_adapter)
    app.add_exception_handler(McpNotFoundError, mcp_not_found_adapter)
    app.add_exception_handler(McpInvalidRequestError, invalid_mcp_request_adapter)
    app.add_exception_handler(MediaNotFoundError, media_not_found_adapter)
    app.add_exception_handler(MediaInvalidRequestError, invalid_media_request_adapter)

    app.add_middleware(DevCorsMiddleware)
    app.add_middleware(RequestContextMiddleware)

    app.include_router(system.router)
    app.include_router(production.router)
    app.include_router(agent.router)
    app.include_router(audit.router)
    app.include_router(runs.router)
    app.include_router(connectors.router)
    app.include_router(delivery.router)
    app.include_router(eval.router)
    app.include_router(tooling.router)
    app.include_router(identity.router)
    app.include_router(knowledge.router)
    app.include_router(models.router)
    app.include_router(training.router)
    app.include_router(tenants.router)
    app.include_router(workers.router)
    app.include_router(smoke.router)

    return app
