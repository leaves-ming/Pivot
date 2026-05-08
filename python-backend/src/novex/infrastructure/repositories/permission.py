from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from pivot.domain.permission import PermissionCheckResult, ResourcePermissionRequest
from pivot.infrastructure.repositories.base import Repository


class PermissionRepository(Repository):
    def __init__(self, session: AsyncSession, tenant_id: str) -> None:
        super().__init__(session, tenant_id)

    async def check_permission(
        self,
        user_id: str,
        permission_code: str,
    ) -> PermissionCheckResult:
        result = await self.session.execute(
            text(
                """
                SELECT EXISTS (
                    SELECT 1
                    FROM sys_tenant_user tenant_user
                    JOIN sys_tenant_user_role tenant_user_role
                        ON tenant_user_role.tenant_user_id = tenant_user.id
                    JOIN sys_tenant_role tenant_role
                        ON tenant_role.id = tenant_user_role.role_id
                    WHERE tenant_user.tenant_id = CAST(:tenant_id AS uuid)
                      AND tenant_user.user_id = CAST(:user_id AS uuid)
                      AND :permission_code = ANY(tenant_role.permission_codes)
                      AND tenant_user.status = 'active'
                )
                """
            ),
            {
                **self.tenant_bindings,
                "user_id": user_id,
                "permission_code": permission_code,
            },
        )
        allowed = bool(result.scalar_one_or_none())
        return _decision(allowed, "permission_not_granted")

    async def check_resource(
        self,
        user_id: str,
        request: ResourcePermissionRequest,
    ) -> PermissionCheckResult:
        tenant_guard = self.require_tenant_guard()
        if tenant_guard.tenant_id != request.tenant_id:
            return PermissionCheckResult("deny", "tenant_mismatch")

        result = await self.session.execute(
            text(
                """
                WITH RECURSIVE user_roles AS (
                    SELECT tenant_role.id
                    FROM sys_tenant_user tenant_user
                    JOIN sys_tenant_user_role tenant_user_role
                        ON tenant_user_role.tenant_user_id = tenant_user.id
                    JOIN sys_tenant_role tenant_role
                        ON tenant_role.id = tenant_user_role.role_id
                    WHERE tenant_user.tenant_id = CAST(:tenant_id AS uuid)
                      AND tenant_user.user_id = CAST(:user_id AS uuid)
                      AND tenant_user.status = 'active'
                ),
                user_groups AS (
                    SELECT member_group.id
                    FROM sys_tenant_user tenant_user
                    JOIN sys_member_group_user group_user
                        ON group_user.tenant_user_id = tenant_user.id
                    JOIN sys_member_group member_group
                        ON member_group.id = group_user.group_id
                    WHERE tenant_user.tenant_id = CAST(:tenant_id AS uuid)
                      AND tenant_user.user_id = CAST(:user_id AS uuid)
                      AND tenant_user.status = 'active'
                ),
                resource_scope AS (
                    SELECT
                        :resource_type AS resource_type,
                        CAST(:resource_id AS uuid) AS resource_id,
                        0 AS depth
                    UNION
                    SELECT DISTINCT
                        parent_link.parent_resource_type AS resource_type,
                        parent_link.parent_resource_id AS resource_id,
                        resource_scope.depth + 1 AS depth
                    FROM resource_scope
                    JOIN sys_resource_permission parent_link
                        ON parent_link.tenant_id = CAST(:tenant_id AS uuid)
                       AND parent_link.resource_type = resource_scope.resource_type
                       AND parent_link.resource_id = resource_scope.resource_id
                       AND parent_link.parent_resource_type IS NOT NULL
                       AND parent_link.parent_resource_id IS NOT NULL
                    WHERE resource_scope.depth < 8
                ),
                matching_permissions AS (
                    SELECT
                        resource_permission.effect,
                        resource_scope.depth,
                        resource_permission.inherited
                    FROM sys_resource_permission resource_permission
                    JOIN resource_scope
                        ON resource_scope.resource_type = resource_permission.resource_type
                       AND resource_scope.resource_id = resource_permission.resource_id
                    WHERE resource_permission.tenant_id = CAST(:tenant_id AS uuid)
                      AND resource_permission.permission = ANY(CAST(:permissions AS text[]))
                      AND (
                        (
                            resource_permission.subject_type = 'user'
                            AND resource_permission.subject_id = CAST(:user_id AS uuid)
                        )
                        OR (
                            resource_permission.subject_type = 'role'
                            AND resource_permission.subject_id IN (SELECT id FROM user_roles)
                        )
                        OR (
                            resource_permission.subject_type = 'group'
                            AND resource_permission.subject_id IN (SELECT id FROM user_groups)
                        )
                      )
                )
                SELECT CASE
                    WHEN EXISTS (
                        SELECT 1
                        FROM matching_permissions
                        WHERE effect = 'deny'
                          AND depth = 0
                          AND inherited = false
                    ) THEN 'deny'
                    WHEN EXISTS (
                        SELECT 1
                        FROM matching_permissions
                        WHERE effect = 'allow'
                          AND depth = 0
                          AND inherited = false
                    ) THEN 'allow'
                    WHEN EXISTS (
                        SELECT 1 FROM matching_permissions WHERE effect = 'deny'
                    ) THEN 'deny'
                    WHEN EXISTS (
                        SELECT 1 FROM matching_permissions WHERE effect = 'allow'
                    ) THEN 'allow'
                    ELSE 'none'
                END
                """
            ),
            {
                **self.tenant_bindings,
                "user_id": user_id,
                "resource_type": request.resource_type,
                "resource_id": request.resource_id,
                "permissions": permission_candidates(request.permission),
            },
        )
        decision = result.scalar_one_or_none()
        if decision == "allow":
            return PermissionCheckResult("allow")
        if decision == "deny":
            return PermissionCheckResult("deny", "resource_permission_denied")
        return PermissionCheckResult("deny", "resource_permission_not_granted")


def permission_candidates(permission: str) -> list[str]:
    if permission == "read":
        return ["read", "manage"]
    return [permission]


def _decision(allowed: bool, reason: str) -> PermissionCheckResult:
    if allowed:
        return PermissionCheckResult("allow")
    return PermissionCheckResult("deny", reason)
