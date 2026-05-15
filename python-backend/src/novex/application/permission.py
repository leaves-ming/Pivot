from __future__ import annotations

from pivot.domain.permission import PermissionCheckResult, ResourcePermissionRequest
from pivot.infrastructure.repositories.permission import PermissionRepository


class PermissionApplicationService:
    def __init__(self, repository: PermissionRepository) -> None:
        self.repository = repository

    async def check_permission(
        self,
        user_id: str,
        permission_code: str,
    ) -> PermissionCheckResult:
        return await self.repository.check_permission(user_id, permission_code)

    async def require_any_permission(
        self,
        user_id: str,
        permission_codes: tuple[str, ...],
    ) -> PermissionCheckResult:
        deny_reasons: list[str] = []
        for permission_code in permission_codes:
            result = await self.check_permission(user_id, permission_code)
            if result.allowed:
                return result
            if result.reason is not None:
                deny_reasons.append(result.reason)
        return PermissionCheckResult(
            "deny",
            deny_reasons[0] if deny_reasons else "permission_not_granted",
        )

    async def check_resource(
        self,
        user_id: str,
        request: ResourcePermissionRequest,
    ) -> PermissionCheckResult:
        return await self.repository.check_resource(user_id, request)
