from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Mapping, Optional

from sqlalchemy.ext.asyncio import AsyncSession


@dataclass(frozen=True)
class Page:
    limit: int
    offset: int


def page_from_params(limit: int = 50, offset: int = 0, max_limit: int = 200) -> Page:
    normalized_limit = max(1, min(limit, max_limit))
    normalized_offset = max(0, offset)
    return Page(limit=normalized_limit, offset=normalized_offset)


def json_object(value: Any) -> dict[str, Any]:
    if value is None:
        return {}
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        decoded = json.loads(value)
        if isinstance(decoded, dict):
            return decoded
    raise ValueError("expected JSON object")


def parse_timestamp(value: Any) -> datetime:
    if isinstance(value, datetime):
        return value
    if isinstance(value, str):
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    raise ValueError("expected timestamp value")


class TenantGuard:
    def __init__(self, tenant_id: str) -> None:
        if not tenant_id or not tenant_id.strip():
            raise ValueError("tenant_id is required")
        self.tenant_id = tenant_id

    def bind(self) -> dict[str, str]:
        return {"tenant_id": self.tenant_id}

    def assert_row(self, row: Mapping[str, Any]) -> None:
        row_tenant_id = row.get("tenant_id")
        if row_tenant_id is not None and row_tenant_id != self.tenant_id:
            raise ValueError("tenant guard rejected cross-tenant row")


class Repository:
    def __init__(self, session: AsyncSession, tenant_id: Optional[str] = None) -> None:
        self.session = session
        self.tenant_guard = TenantGuard(tenant_id) if tenant_id else None

    @property
    def tenant_bindings(self) -> dict[str, str]:
        if self.tenant_guard is None:
            return {}
        return self.tenant_guard.bind()

    def require_tenant_guard(self) -> TenantGuard:
        if self.tenant_guard is None:
            raise ValueError("tenant guard is required")
        return self.tenant_guard
