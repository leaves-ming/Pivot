from __future__ import annotations

import contextvars
import logging
from time import monotonic
from uuid import uuid4

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

from pivot.api.context import TenantContext, tenant_context_from_headers

REQUEST_ID_HEADER = "x-request-id"

request_id_var: contextvars.ContextVar[str] = contextvars.ContextVar(
    "request_id",
    default="-",
)
tenant_id_var: contextvars.ContextVar[str] = contextvars.ContextVar(
    "tenant_id",
    default="-",
)
trace_id_var: contextvars.ContextVar[str] = contextvars.ContextVar(
    "trace_id",
    default="-",
)

LOGGER = logging.getLogger("pivot.http")


class RequestContextMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        request_id = _request_id(request)
        context = tenant_context_from_headers(request.headers)
        trace_id = request.headers.get("x-pivot-trace-id") or request_id

        request.state.request_id = request_id
        request.state.tenant_context = context

        request_token = request_id_var.set(request_id)
        tenant_token = tenant_id_var.set(context.tenant_id)
        trace_token = trace_id_var.set(trace_id)
        started_at = monotonic()
        try:
            response = await call_next(request)
        finally:
            request_id_var.reset(request_token)
            tenant_id_var.reset(tenant_token)
            trace_id_var.reset(trace_token)

        response.headers[REQUEST_ID_HEADER] = request_id
        _apply_cors_headers(response)
        elapsed_ms = (monotonic() - started_at) * 1000
        LOGGER.info(
            "request_complete",
            extra={
                "method": request.method,
                "path": request.url.path,
                "status_code": response.status_code,
                "duration_ms": round(elapsed_ms, 2),
                "request_id": request_id,
                "tenant_id": context.tenant_id,
                "trace_id": trace_id,
            },
        )
        return response


class DevCorsMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        if request.method == "OPTIONS":
            response = Response(status_code=204)
        else:
            response = await call_next(request)
        _apply_cors_headers(response)
        return response


def current_tenant_context(request: Request) -> TenantContext:
    context = getattr(request.state, "tenant_context", None)
    if isinstance(context, TenantContext):
        return context
    return tenant_context_from_headers(request.headers)


def _request_id(request: Request) -> str:
    incoming = request.headers.get(REQUEST_ID_HEADER)
    if isinstance(incoming, str) and incoming.strip():
        return incoming.strip()
    return f"req-{uuid4()}"


def _apply_cors_headers(response: Response) -> None:
    response.headers["access-control-allow-origin"] = "*"
    response.headers["access-control-allow-methods"] = "GET,POST,PATCH,DELETE,OPTIONS"
    response.headers["access-control-allow-headers"] = (
        "content-type,x-request-id,x-pivot-tenant-id,x-pivot-user-id,x-pivot-role-codes,"
        "x-pivot-worker-id,x-pivot-signature,x-pivot-idempotency-key,x-pivot-trace-id"
    )
