import { apiRequest } from "./client";

export type ConnectorCredentialRequest = {
  token?: string;
  app_id?: string;
  app_secret?: string;
  scopes?: string[];
  auth_type: string;
};

export type RepoSearchRequest = {
  query: string;
};

export type ReadGitHubResourceRequest = {
  repo: string;
  path?: string;
  reference?: string;
  number?: number;
};

export type UpsertFeishuGroupRequest = {
  name: string;
  chat_id: string;
  message_template: string;
  enabled: boolean;
  metadata: Record<string, unknown>;
};

export type SendFeishuMessageRequest = {
  chat_id: string;
  title: string;
  message: string;
  metadata: Record<string, unknown>;
};

export function getGitHubConnector() {
  return apiRequest<Record<string, unknown>>("/api/admin/connectors/github");
}

export function getGitHubCredential() {
  return apiRequest<Record<string, unknown> | null>("/api/admin/connectors/github/credential");
}

export function bindGitHubCredential(request: ConnectorCredentialRequest) {
  return apiRequest<Record<string, unknown>>("/api/admin/connectors/github/credential", {
    method: "POST",
    body: JSON.stringify(request)
  });
}

export function listGitHubRepos() {
  return apiRequest<Record<string, unknown>[]>("/api/admin/connectors/github/repos");
}

export function searchGitHubRepos(request: RepoSearchRequest) {
  return apiRequest<Record<string, unknown>[]>("/api/admin/connectors/github/repos/search", {
    method: "POST",
    body: JSON.stringify(request)
  });
}

export function readGitHubFile(request: ReadGitHubResourceRequest) {
  return apiRequest<Record<string, unknown>>("/api/admin/connectors/github/read-file", {
    method: "POST",
    body: JSON.stringify(request)
  });
}

export function readGitHubIssue(request: ReadGitHubResourceRequest) {
  return apiRequest<Record<string, unknown>>("/api/admin/connectors/github/issues/read", {
    method: "POST",
    body: JSON.stringify(request)
  });
}

export function readGitHubPullRequest(request: ReadGitHubResourceRequest) {
  return apiRequest<Record<string, unknown>>("/api/admin/connectors/github/pulls/read", {
    method: "POST",
    body: JSON.stringify(request)
  });
}

export function getFeishuConnector() {
  return apiRequest<Record<string, unknown>>("/api/admin/connectors/feishu");
}

export function getFeishuCredential() {
  return apiRequest<Record<string, unknown> | null>("/api/admin/connectors/feishu/credential");
}

export function bindFeishuCredential(request: ConnectorCredentialRequest) {
  return apiRequest<Record<string, unknown>>("/api/admin/connectors/feishu/credential", {
    method: "POST",
    body: JSON.stringify(request)
  });
}

export function listFeishuGroups() {
  return apiRequest<Record<string, unknown>[]>("/api/admin/connectors/feishu/groups");
}

export function upsertFeishuGroup(request: UpsertFeishuGroupRequest) {
  return apiRequest<Record<string, unknown>>("/api/admin/connectors/feishu/groups", {
    method: "POST",
    body: JSON.stringify(request)
  });
}

export function sendFeishuMessage(request: SendFeishuMessageRequest) {
  return apiRequest<Record<string, unknown>>("/api/admin/connectors/feishu/send-message", {
    method: "POST",
    body: JSON.stringify(request)
  });
}
