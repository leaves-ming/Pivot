from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel


class IdentityProviderSummary(BaseModel):
    id: str
    tenant_id: str
    provider_type: str
    name: str
    client_id: Optional[str]
    allowed_domains: List[str]
    enabled: bool


class ExternalAccountSummary(BaseModel):
    id: str
    provider_id: str
    external_subject: str
    user_id: str
    metadata: Dict[str, Any]
    last_login_recorded: bool


class OAuthStateSummary(BaseModel):
    state_id: str
    provider_id: str
    redirect_uri: str
    nonce_present: bool
    consumed: bool
    state_hash_preview: str


class OAuthStateCreateResult(BaseModel):
    state_id: str
    expires_at: str


class ConsumedOAuthState(BaseModel):
    provider_id: str
    allowed_domains: List[str]
    tenant_policy: Dict[str, Any]


class IdentitySmokeResult(BaseModel):
    provider: IdentityProviderSummary
    oauth_state: OAuthStateSummary
    external_account: ExternalAccountSummary


class GitHubLoginResponse(BaseModel):
    provider: IdentityProviderSummary
    state_id: str
    state: str
    authorization_url: str
    dev_callback_url: str
    requested_scopes: List[str]
    repo_access_granted: bool
    expires_at: str


class GitHubCallbackRequest(BaseModel):
    code: str
    state: str


class GitHubCallbackResponse(BaseModel):
    provider: IdentityProviderSummary
    external_account: ExternalAccountSummary
    github_login: str
    email: str
    repo_access_granted: bool


class GitHubUnlinkResponse(BaseModel):
    removed: bool
    external_account_id: Optional[str]
