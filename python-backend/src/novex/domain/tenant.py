from __future__ import annotations

from dataclasses import dataclass

from pydantic import BaseModel

TENANT_HEADER = "x-pivot-tenant-id"
USER_HEADER = "x-pivot-user-id"
ROLE_CODES_HEADER = "x-pivot-role-codes"

DEFAULT_TENANT_ID = "00000000-0000-0000-0000-000000000101"
DEFAULT_USER_ID = "00000000-0000-0000-0000-000000009001"
DEFAULT_ROLE_CODES = ["customer_admin"]


@dataclass(frozen=True)
class TenantContext:
    tenant_id: str
    user_id: str
    role_codes: list[str]


class TenantSummary(BaseModel):
    id: str
    code: str
    name: str
    status: str
