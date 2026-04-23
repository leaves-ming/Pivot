from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

PermissionDecision = Literal["allow", "deny"]


@dataclass(frozen=True)
class PermissionCheckResult:
    decision: PermissionDecision
    reason: str | None = None

    @property
    def allowed(self) -> bool:
        return self.decision == "allow"


@dataclass(frozen=True)
class ResourcePermissionRequest:
    tenant_id: str
    resource_type: str
    resource_id: str
    permission: str
