from __future__ import annotations

from pivot.application.tenant import TenantContextResolver
from pivot.domain.tenant import (
    DEFAULT_ROLE_CODES,
    DEFAULT_TENANT_ID,
    DEFAULT_USER_ID,
    ROLE_CODES_HEADER,
    TENANT_HEADER,
    USER_HEADER,
)


def test_tenant_context_resolver_defaults_match_development_context() -> None:
    context = TenantContextResolver().resolve({})

    assert context.tenant_id == DEFAULT_TENANT_ID
    assert context.user_id == DEFAULT_USER_ID
    assert context.role_codes == DEFAULT_ROLE_CODES


def test_tenant_context_resolver_parses_case_insensitive_headers_and_roles() -> None:
    context = TenantContextResolver().resolve(
        {
            TENANT_HEADER.upper(): " tenant-a ",
            USER_HEADER.upper(): " user-a ",
            ROLE_CODES_HEADER.upper(): "platform_admin, ai:dashboard:view, ",
        }
    )

    assert context.tenant_id == "tenant-a"
    assert context.user_id == "user-a"
    assert context.role_codes == ["platform_admin", "ai:dashboard:view"]


def test_tenant_context_resolver_falls_back_when_role_header_is_empty() -> None:
    context = TenantContextResolver().resolve({ROLE_CODES_HEADER: " , "})

    assert context.role_codes == DEFAULT_ROLE_CODES
