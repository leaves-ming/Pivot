from __future__ import annotations

from enum import Enum
from typing import Any, Dict, Optional

from pydantic import BaseModel, Field


class AuditOutcome(str, Enum):
    SUCCESS = "success"
    DENIED = "denied"
    FAILED = "failed"


class AuditEvent(BaseModel):
    tenant_id: Optional[str]
    actor_user_id: Optional[str]
    action: str
    resource_type: Optional[str] = None
    resource_id: Optional[str] = None
    outcome: AuditOutcome = AuditOutcome.SUCCESS
    request_id: Optional[str] = None
    trace_id: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)

    @classmethod
    def skeleton(cls, action: str) -> AuditEvent:
        return cls(
            tenant_id="00000000-0000-0000-0000-000000000101",
            actor_user_id="00000000-0000-0000-0000-000000009001",
            action=action,
            resource_type=None,
            resource_id=None,
            outcome=AuditOutcome.SUCCESS,
            trace_id="trace-demo",
        )


class AuditLogEntry(BaseModel):
    id: str
    tenant_id: Optional[str]
    actor_user_id: Optional[str]
    actor_type: str
    action: str
    resource_type: Optional[str]
    resource_id: Optional[str]
    outcome: str
    request_id: Optional[str]
    trace_id: Optional[str]
    metadata: Dict[str, Any]
    created_at: str
