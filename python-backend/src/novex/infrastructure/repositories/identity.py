from __future__ import annotations

import json
from typing import Any, Dict, Optional, cast

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from pivot.domain.identity import (
    ConsumedOAuthState,
    ExternalAccountSummary,
    IdentityProviderSummary,
    OAuthStateCreateResult,
)
from pivot.infrastructure.repositories.base import Repository


class IdentityRepository(Repository):
    def __init__(self, session: AsyncSession, tenant_id: str) -> None:
        super().__init__(session, tenant_id)

    async def github_account(
        self,
        user_id: str,
        provider_type: str = "github",
    ) -> Optional[ExternalAccountSummary]:
        result = await self.session.execute(
            text(
                """
                SELECT
                    account.id::text AS id,
                    account.provider_id::text AS provider_id,
                    account.external_subject,
                    account.user_id::text AS user_id,
                    account.metadata,
                    account.last_login_at IS NOT NULL AS last_login_recorded
                FROM sys_external_account account
                JOIN sys_identity_provider provider ON provider.id = account.provider_id
                WHERE account.tenant_id = CAST(:tenant_id AS uuid)
                  AND account.user_id = CAST(:user_id AS uuid)
                  AND provider.provider_type = :provider_type
                ORDER BY account.updated_at DESC
                LIMIT 1
                """
            ),
            {
                **self.tenant_bindings,
                "user_id": user_id,
                "provider_type": provider_type,
            },
        )
        row = result.mappings().first()
        return ExternalAccountSummary.model_validate(dict(row)) if row else None

    async def unlink_external_account(
        self,
        user_id: str,
        provider_type: str = "github",
    ) -> Optional[str]:
        result = await self.session.execute(
            text(
                """
                DELETE FROM sys_external_account account
                USING sys_identity_provider provider
                WHERE provider.id = account.provider_id
                  AND account.tenant_id = CAST(:tenant_id AS uuid)
                  AND account.user_id = CAST(:user_id AS uuid)
                  AND provider.provider_type = :provider_type
                RETURNING account.id::text
                """
            ),
            {
                **self.tenant_bindings,
                "user_id": user_id,
                "provider_type": provider_type,
            },
        )
        value = result.scalar_one_or_none()
        return str(value) if value is not None else None

    async def provider_by_id(self, provider_id: str) -> Optional[IdentityProviderSummary]:
        result = await self.session.execute(
            text(
                """
                SELECT
                    id::text AS id,
                    tenant_id::text AS tenant_id,
                    provider_type,
                    name,
                    client_id,
                    allowed_domains,
                    enabled
                FROM sys_identity_provider
                WHERE tenant_id = CAST(:tenant_id AS uuid)
                  AND id = CAST(:provider_id AS uuid)
                  AND enabled = true
                LIMIT 1
                """
            ),
            {**self.tenant_bindings, "provider_id": provider_id},
        )
        row = result.mappings().first()
        return IdentityProviderSummary.model_validate(dict(row)) if row else None

    async def bind_external_account(
        self,
        user_id: str,
        provider_id: str,
        external_subject: str,
        metadata: Dict[str, Any],
    ) -> ExternalAccountSummary:
        result = await self.session.execute(
            text(
                """
                INSERT INTO sys_external_account (
                    tenant_id,
                    provider_id,
                    external_subject,
                    user_id,
                    metadata,
                    last_login_at
                )
                VALUES (
                    CAST(:tenant_id AS uuid),
                    CAST(:provider_id AS uuid),
                    :external_subject,
                    CAST(:user_id AS uuid),
                    CAST(:metadata AS jsonb),
                    now()
                )
                ON CONFLICT (provider_id, external_subject)
                DO UPDATE SET
                    user_id = EXCLUDED.user_id,
                    metadata = EXCLUDED.metadata,
                    last_login_at = now(),
                    updated_at = now()
                RETURNING
                    id::text AS id,
                    provider_id::text AS provider_id,
                    external_subject,
                    user_id::text AS user_id,
                    metadata,
                    last_login_at IS NOT NULL AS last_login_recorded
                """
            ),
            {
                **self.tenant_bindings,
                "provider_id": provider_id,
                "external_subject": external_subject,
                "user_id": user_id,
                "metadata": json.dumps(metadata),
            },
        )
        account: ExternalAccountSummary = ExternalAccountSummary.model_validate(
            dict(result.mappings().one())
        )
        return account

    async def find_identity_provider(
        self,
        provider_type: str,
        name: str,
    ) -> Optional[IdentityProviderSummary]:
        result = await self.session.execute(
            text(
                """
                SELECT
                    id::text AS id,
                    tenant_id::text AS tenant_id,
                    provider_type,
                    name,
                    client_id,
                    allowed_domains,
                    enabled
                FROM sys_identity_provider
                WHERE tenant_id = CAST(:tenant_id AS uuid)
                  AND provider_type = :provider_type
                  AND name = :name
                ORDER BY created_at DESC
                LIMIT 1
                """
            ),
            {**self.tenant_bindings, "provider_type": provider_type, "name": name},
        )
        row = result.mappings().first()
        return IdentityProviderSummary.model_validate(dict(row)) if row else None

    async def create_identity_provider(
        self,
        provider_type: str,
        name: str,
        client_id: str,
        allowed_domains: list[str],
        tenant_policy: Dict[str, Any],
    ) -> IdentityProviderSummary:
        result = await self.session.execute(
            text(
                """
                INSERT INTO sys_identity_provider (
                    tenant_id,
                    provider_type,
                    name,
                    client_id,
                    allowed_domains,
                    tenant_policy,
                    enabled
                )
                VALUES (
                    CAST(:tenant_id AS uuid),
                    :provider_type,
                    :name,
                    :client_id,
                    :allowed_domains,
                    CAST(:tenant_policy AS jsonb),
                    true
                )
                RETURNING
                    id::text AS id,
                    tenant_id::text AS tenant_id,
                    provider_type,
                    name,
                    client_id,
                    allowed_domains,
                    enabled
                """
            ),
            {
                **self.tenant_bindings,
                "provider_type": provider_type,
                "name": name,
                "client_id": client_id,
                "allowed_domains": allowed_domains,
                "tenant_policy": json.dumps(tenant_policy),
            },
        )
        provider: IdentityProviderSummary = IdentityProviderSummary.model_validate(
            dict(result.mappings().one())
        )
        return provider

    async def create_oauth_state(
        self,
        provider_id: str,
        state_hash: str,
        redirect_uri: str,
        nonce: str,
        ttl_seconds: int,
    ) -> OAuthStateCreateResult:
        result = await self.session.execute(
            text(
                """
                INSERT INTO sys_oauth_state (
                    provider_id,
                    state_hash,
                    redirect_uri,
                    nonce,
                    expires_at
                )
                VALUES (
                    CAST(:provider_id AS uuid),
                    :state_hash,
                    :redirect_uri,
                    :nonce,
                    now() + (:ttl_seconds * interval '1 second')
                )
                RETURNING id::text AS state_id, expires_at::text AS expires_at
                """
            ),
            {
                "provider_id": provider_id,
                "state_hash": state_hash,
                "redirect_uri": redirect_uri,
                "nonce": nonce,
                "ttl_seconds": ttl_seconds,
            },
        )
        row = result.mappings().one()
        return cast(OAuthStateCreateResult, OAuthStateCreateResult.model_validate(dict(row)))

    async def consume_oauth_state(
        self,
        provider_id: str,
        state_hash: str,
    ) -> Optional[str]:
        result = await self.session.execute(
            text(
                """
                UPDATE sys_oauth_state
                SET consumed_at = now()
                WHERE provider_id = CAST(:provider_id AS uuid)
                  AND state_hash = :state_hash
                  AND consumed_at IS NULL
                  AND expires_at > now()
                RETURNING id::text
                """
            ),
            {"provider_id": provider_id, "state_hash": state_hash},
        )
        consumed_id = result.scalar_one_or_none()
        return str(consumed_id) if consumed_id is not None else None

    async def consume_github_oauth_state(
        self,
        state_hash: str,
        provider_type: str = "github",
    ) -> Optional[ConsumedOAuthState]:
        result = await self.session.execute(
            text(
                """
                UPDATE sys_oauth_state state
                SET consumed_at = now()
                FROM sys_identity_provider provider
                WHERE state.provider_id = provider.id
                  AND provider.tenant_id = CAST(:tenant_id AS uuid)
                  AND provider.provider_type = :provider_type
                  AND state.state_hash = :state_hash
                  AND state.consumed_at IS NULL
                  AND state.expires_at > now()
                RETURNING
                    provider.id::text AS provider_id,
                    provider.allowed_domains,
                    provider.tenant_policy
                """
            ),
            {
                **self.tenant_bindings,
                "provider_type": provider_type,
                "state_hash": state_hash,
            },
        )
        row = result.mappings().first()
        return ConsumedOAuthState.model_validate(dict(row)) if row else None
