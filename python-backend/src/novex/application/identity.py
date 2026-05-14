from __future__ import annotations

import base64
import hashlib
from typing import Any, Dict, Optional
from uuid import uuid4

from pivot.domain.identity import (
    ExternalAccountSummary,
    GitHubCallbackRequest,
    GitHubCallbackResponse,
    GitHubLoginResponse,
    GitHubUnlinkResponse,
    IdentityProviderSummary,
    IdentitySmokeResult,
    OAuthStateSummary,
)
from pivot.infrastructure.repositories.identity import IdentityRepository

MOCK_PROVIDER_TYPE = "github"
MOCK_PROVIDER_NAME = "GitHub Demo OAuth"
MOCK_CLIENT_ID = "pivot-github-client-dev"
MOCK_REDIRECT_URI = "http://127.0.0.1:8080/api/auth/github/callback"
MOCK_EXTERNAL_SUBJECT = "github:pivot-demo-user"
MOCK_STATE_TTL_SECONDS = 300
GITHUB_AUTHORIZE_URL = "https://github.com/login/oauth/authorize"
GITHUB_LOGIN_SCOPES = ["read:user", "user:email"]


class IdentityApplicationError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class IdentityApplicationService:
    def __init__(self, repository: IdentityRepository) -> None:
        self.repository = repository

    async def github_account(self, user_id: str) -> Optional[ExternalAccountSummary]:
        return await self.repository.github_account(user_id)

    async def provider_by_id(self, provider_id: str) -> Optional[IdentityProviderSummary]:
        return await self.repository.provider_by_id(provider_id)

    async def unlink_github_account(self, user_id: str) -> GitHubUnlinkResponse:
        external_account_id = await self.repository.unlink_external_account(user_id)
        return GitHubUnlinkResponse(
            removed=external_account_id is not None,
            external_account_id=external_account_id,
        )

    async def create_github_login(self) -> GitHubLoginResponse:
        provider = await self._ensure_mock_provider()
        raw_state = str(uuid4())
        nonce = str(uuid4())
        redirect_uri = MOCK_REDIRECT_URI
        created = await self.repository.create_oauth_state(
            provider_id=provider.id,
            state_hash=_hash_oauth_state(raw_state),
            redirect_uri=redirect_uri,
            nonce=nonce,
            ttl_seconds=MOCK_STATE_TTL_SECONDS,
        )
        client_id = provider.client_id or MOCK_CLIENT_ID
        authorization_url = _github_authorization_url(client_id, redirect_uri, raw_state)
        return GitHubLoginResponse(
            provider=provider,
            state_id=created.state_id,
            state=raw_state,
            authorization_url=authorization_url,
            dev_callback_url=(
                f"{redirect_uri}?code=pivot-demo-code&state={_encode_query(raw_state)}"
            ),
            requested_scopes=GITHUB_LOGIN_SCOPES,
            repo_access_granted=False,
            expires_at=created.expires_at,
        )

    async def complete_github_login(
        self,
        user_id: str,
        request: GitHubCallbackRequest,
    ) -> GitHubCallbackResponse:
        code = _required_text(request.code, "code")
        raw_state = _required_text(request.state, "state")
        consumed = await self.repository.consume_github_oauth_state(
            _hash_oauth_state(raw_state),
            MOCK_PROVIDER_TYPE,
        )
        if consumed is None:
            raise IdentityApplicationError(
                "oauth_state_not_consumed",
                "OAuth state could not be consumed",
            )
        provider = await self.repository.provider_by_id(consumed.provider_id)
        if provider is None:
            raise IdentityApplicationError("not_found", "identity provider was not found")
        profile = _mock_github_profile(code)
        _enforce_github_policy(profile, consumed.allowed_domains, consumed.tenant_policy)
        external_account = await self.repository.bind_external_account(
            user_id=user_id,
            provider_id=provider.id,
            external_subject=profile.external_subject,
            metadata={
                "provider": "github",
                "login": profile.login,
                "email": profile.email,
                "verified_email": profile.verified_email,
                "organizations": profile.organizations,
                "oauth_code_preview": _preview_hash(_hash_oauth_state(code)),
                "oauth_scopes": GITHUB_LOGIN_SCOPES,
                "repo_access_granted": False,
                "repo_permission_source": "not_requested",
            },
        )
        return GitHubCallbackResponse(
            provider=provider,
            external_account=external_account,
            github_login=profile.login,
            email=profile.email,
            repo_access_granted=False,
        )

    async def bind_external_account(
        self,
        user_id: str,
        provider_id: str,
        external_subject: str,
        metadata: Dict[str, Any],
    ) -> ExternalAccountSummary:
        return await self.repository.bind_external_account(
            user_id=user_id,
            provider_id=provider_id,
            external_subject=external_subject,
            metadata=metadata,
        )

    async def run_mock_identity_flow(self, user_id: str) -> IdentitySmokeResult:
        provider = await self._ensure_mock_provider()
        oauth_state = await self._create_and_consume_mock_state(provider)
        external_account = await self.repository.bind_external_account(
            user_id=user_id,
            provider_id=provider.id,
            external_subject=MOCK_EXTERNAL_SUBJECT,
            metadata={"source": "mock"},
        )
        return IdentitySmokeResult(
            provider=provider,
            oauth_state=oauth_state,
            external_account=external_account,
        )

    async def _ensure_mock_provider(self) -> IdentityProviderSummary:
        existing = await self.repository.find_identity_provider(
            MOCK_PROVIDER_TYPE,
            MOCK_PROVIDER_NAME,
        )
        if existing is not None:
            return existing
        return await self.repository.create_identity_provider(
            provider_type=MOCK_PROVIDER_TYPE,
            name=MOCK_PROVIDER_NAME,
            client_id=MOCK_CLIENT_ID,
            allowed_domains=["pivot.local"],
            tenant_policy={"require_verified_email": True},
        )

    async def _create_and_consume_mock_state(
        self,
        provider: IdentityProviderSummary,
    ) -> OAuthStateSummary:
        raw_state = str(uuid4())
        nonce = str(uuid4())
        state_hash = _hash_oauth_state(raw_state)
        state_id = await self.repository.create_oauth_state(
            provider_id=provider.id,
            state_hash=state_hash,
            redirect_uri=MOCK_REDIRECT_URI,
            nonce=nonce,
            ttl_seconds=MOCK_STATE_TTL_SECONDS,
        )
        consumed_id = await self.repository.consume_oauth_state(provider.id, state_hash)
        return OAuthStateSummary(
            state_id=state_id.state_id,
            provider_id=provider.id,
            redirect_uri=MOCK_REDIRECT_URI,
            nonce_present=True,
            consumed=consumed_id == state_id.state_id,
            state_hash_preview=_preview_hash(state_hash),
        )


def _hash_oauth_state(raw_state: str) -> str:
    digest = hashlib.sha256(raw_state.encode("utf-8")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def _preview_hash(value: str) -> str:
    return f"{value[:16]}..."


class _MockGitHubProfile:
    def __init__(self, code: str) -> None:
        suffix = _preview_hash(_hash_oauth_state(code)).removesuffix("...").lower()
        self.external_subject = MOCK_EXTERNAL_SUBJECT
        self.login = f"pivot-demo-{suffix}"
        self.email = "admin@pivot.local"
        self.verified_email = True
        self.organizations = ["pivot"]


def _mock_github_profile(code: str) -> _MockGitHubProfile:
    return _MockGitHubProfile(code)


def _enforce_github_policy(
    profile: _MockGitHubProfile,
    allowed_domains: list[str],
    tenant_policy: Dict[str, Any],
) -> None:
    if not profile.verified_email:
        raise IdentityApplicationError(
            "policy_denied",
            "GitHub email is not verified",
        )
    if allowed_domains:
        _, separator, domain = profile.email.rpartition("@")
        if not separator:
            raise IdentityApplicationError("policy_denied", "GitHub email has no domain")
        if domain not in allowed_domains:
            raise IdentityApplicationError(
                "policy_denied",
                f"email domain {domain} is not allowed",
            )
    allowed_orgs = [
        str(value) for value in tenant_policy.get("allowed_orgs", []) if isinstance(value, str)
    ]
    if allowed_orgs and not any(org in allowed_orgs for org in profile.organizations):
        raise IdentityApplicationError(
            "policy_denied",
            "GitHub organization is not allowed",
        )


def _required_text(value: str, field: str) -> str:
    trimmed = value.strip()
    if not trimmed:
        raise IdentityApplicationError("invalid_request", f"{field} is required")
    return trimmed


def _github_authorization_url(client_id: str, redirect_uri: str, state: str) -> str:
    scope = " ".join(GITHUB_LOGIN_SCOPES)
    return (
        f"{GITHUB_AUTHORIZE_URL}?client_id={_encode_query(client_id)}"
        f"&redirect_uri={_encode_query(redirect_uri)}"
        f"&scope={_encode_query(scope)}"
        f"&state={_encode_query(state)}"
        "&allow_signup=true"
    )


def _encode_query(value: str) -> str:
    encoded: list[str] = []
    for byte in value.encode("utf-8"):
        char = chr(byte)
        if char.isalnum() or char in "-_.~":
            encoded.append(char)
        else:
            encoded.append(f"%{byte:02X}")
    return "".join(encoded)
