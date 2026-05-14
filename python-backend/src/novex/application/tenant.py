from __future__ import annotations

from typing import Mapping, cast

from pivot.domain.tenant import (
    DEFAULT_ROLE_CODES,
    DEFAULT_TENANT_ID,
    DEFAULT_USER_ID,
    ROLE_CODES_HEADER,
    TENANT_HEADER,
    USER_HEADER,
    TenantContext,
    TenantSummary,
)
from pivot.infrastructure.repositories.tenant import TenantRepository


class TenantContextResolver:
    def resolve(self, headers: Mapping[str, str | None]) -> TenantContext:
        normalized_headers = _normalize_headers(headers)
        tenant_id = _header_value(normalized_headers, TENANT_HEADER) or DEFAULT_TENANT_ID
        user_id = _header_value(normalized_headers, USER_HEADER) or DEFAULT_USER_ID
        role_codes_raw = _header_value(normalized_headers, ROLE_CODES_HEADER)
        role_codes = (
            _parse_role_codes(role_codes_raw) if role_codes_raw else DEFAULT_ROLE_CODES.copy()
        )
        return TenantContext(tenant_id=tenant_id, user_id=user_id, role_codes=role_codes)


class TenantApplicationService:
    def __init__(self, repository: TenantRepository) -> None:
        self.repository = repository

    async def list_tenants(self) -> list[TenantSummary]:
        return cast(list[TenantSummary], await self.repository.list_tenants())


def _normalize_headers(headers: Mapping[str, str | None]) -> dict[str, str | None]:
    return {key.lower(): value for key, value in headers.items()}


def _header_value(headers: Mapping[str, str | None], name: str) -> str | None:
    value = headers.get(name.lower())
    if isinstance(value, str) and value.strip():
        return value.strip()
    return None


def _parse_role_codes(value: str) -> list[str]:
    role_codes = [role.strip() for role in value.split(",") if role.strip()]
    return role_codes or DEFAULT_ROLE_CODES.copy()
