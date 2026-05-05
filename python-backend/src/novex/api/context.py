from __future__ import annotations

from starlette.datastructures import Headers

from pivot.application.tenant import TenantContextResolver
from pivot.domain.tenant import (
    DEFAULT_ROLE_CODES,
    DEFAULT_TENANT_ID,
    DEFAULT_USER_ID,
    ROLE_CODES_HEADER,
    TENANT_HEADER,
    USER_HEADER,
    TenantContext,
)

__all__ = [
    "DEFAULT_ROLE_CODES",
    "DEFAULT_TENANT_ID",
    "DEFAULT_USER_ID",
    "ROLE_CODES_HEADER",
    "TENANT_HEADER",
    "USER_HEADER",
    "TenantContext",
    "tenant_context_from_headers",
]


def tenant_context_from_headers(headers: Headers) -> TenantContext:
    return TenantContextResolver().resolve(
        {
            TENANT_HEADER: headers.get(TENANT_HEADER),
            USER_HEADER: headers.get(USER_HEADER),
            ROLE_CODES_HEADER: headers.get(ROLE_CODES_HEADER),
        }
    )
