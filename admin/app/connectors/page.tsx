"use client";

import { Cable, FileText, GitBranch, KeyRound, MessageSquare, RefreshCw, Search, Send } from "lucide-react";
import { FormEvent, useEffect, useState } from "react";
import { AdminShell } from "../components/admin-shell";

const API_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL ??
  process.env.NEXT_PUBLIC_PIVOT_API_URL ??
  process.env.NEXT_PUBLIC_PIVOT_BACKEND_URL ??
  "http://127.0.0.1:8080";
const TENANT_ID = "00000000-0000-0000-0000-000000000101";
const USER_ID = "00000000-0000-0000-0000-000000009001";

type ApiEnvelope<T> = {
  data: T;
};

type ApiErrorEnvelope = {
  error?: {
    code: string;
    message: string;
  };
};

type GitHubConnector = {
  id: string;
  code: string;
  provider: string;
  auth_type: string;
  enabled: boolean;
  credential_count: number;
};

type FeishuConnector = GitHubConnector & {
  group_count: number;
};

type GitHubCredential = {
  id: string;
  auth_type: string;
  scopes: string[];
  masked_value: string;
};

type FeishuCredential = GitHubCredential;

type FeishuGroup = {
  id: string;
  connector_id: string;
  name: string;
  chat_id: string;
  message_template: string;
  enabled: boolean;
  metadata: Record<string, unknown>;
};

type FeishuSendResult = {
  delivery_id: string;
  status: string;
  chat_id: string;
  message: string;
  tool_call_id: string;
  notification_id: string | null;
  approval_required: boolean;
};

type ToolCall = {
  id: string;
  tool_code: string;
  status: string;
  input: Record<string, unknown>;
  output: Record<string, unknown>;
  risk_result: Record<string, unknown>;
  created_at: string;
};

type GitHubRepo = {
  full_name: string;
  private: boolean;
  default_branch: string;
  description: string;
};

type GitHubFile = {
  repo: string;
  path: string;
  reference: string;
  content: string;
};

type GitHubIssue = {
  repo: string;
  number: number;
  title: string;
  state: string;
  body: string;
};

type GitHubPullRequest = GitHubIssue & {
  base: string;
  head: string;
};

type ReadResult = GitHubFile | GitHubIssue | GitHubPullRequest | null;

export default function ConnectorsPage() {
  const [connector, setConnector] = useState<GitHubConnector | null>(null);
  const [credential, setCredential] = useState<GitHubCredential | null>(null);
  const [feishuConnector, setFeishuConnector] = useState<FeishuConnector | null>(null);
  const [feishuCredential, setFeishuCredential] = useState<FeishuCredential | null>(null);
  const [feishuGroups, setFeishuGroups] = useState<FeishuGroup[]>([]);
  const [feishuCalls, setFeishuCalls] = useState<ToolCall[]>([]);
  const [repos, setRepos] = useState<GitHubRepo[]>([]);
  const [query, setQuery] = useState("pivot");
  const [repo, setRepo] = useState("pivot/ai-agent-foundation");
  const [path, setPath] = useState("README.md");
  const [number, setNumber] = useState(42);
  const [readMode, setReadMode] = useState<"file" | "issue" | "pull">("file");
  const [readResult, setReadResult] = useState<ReadResult>(null);
  const [feishuChatId, setFeishuChatId] = useState("oc_pivot_training_demo");
  const [feishuGroupName, setFeishuGroupName] = useState("Training Required Group");
  const [feishuMessage, setFeishuMessage] = useState("New required training is available.");
  const [feishuTitle, setFeishuTitle] = useState("Required training");
  const [feishuSendResult, setFeishuSendResult] = useState<FeishuSendResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    void refreshConnector();
  }, []);

  async function refreshConnector() {
    setBusy(true);
    setError(null);
    try {
      const [nextConnector, nextCredential] = await Promise.all([
        apiRequest<GitHubConnector>("/api/admin/connectors/github"),
        apiRequest<GitHubCredential | null>("/api/admin/connectors/github/credential")
      ]);
      setConnector(nextConnector);
      setCredential(nextCredential);
      if (nextCredential) {
        await loadRepos();
      }
      await refreshFeishuConnector();
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setBusy(false);
    }
  }

  async function bindCredential() {
    setBusy(true);
    setNotice(null);
    setError(null);
    try {
      const nextCredential = await apiRequest<GitHubCredential>("/api/admin/connectors/github/credential", {
        method: "POST",
        body: JSON.stringify({
          token: "ghp_pivot_demo_connector_token",
          scopes: ["repo:read", "read:org"],
          auth_type: "user_token"
        })
      });
      setCredential(nextCredential);
      setNotice("GitHub connector credential bound");
      await loadRepos();
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setBusy(false);
    }
  }

  async function loadRepos() {
    const nextRepos = await apiRequest<GitHubRepo[]>("/api/admin/connectors/github/repos");
    setRepos(nextRepos);
  }

  async function searchRepos(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setNotice(null);
    setError(null);
    try {
      const nextRepos = await apiRequest<GitHubRepo[]>("/api/admin/connectors/github/repos/search", {
        method: "POST",
        body: JSON.stringify({ query })
      });
      setRepos(nextRepos);
      setNotice(`Found ${nextRepos.length} repositories`);
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setBusy(false);
    }
  }

  async function readGitHubResource(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setNotice(null);
    setError(null);
    try {
      if (readMode === "file") {
        const file = await apiRequest<GitHubFile>("/api/admin/connectors/github/read-file", {
          method: "POST",
          body: JSON.stringify({ repo, path, reference: "main" })
        });
        setReadResult(file);
      } else if (readMode === "issue") {
        const issue = await apiRequest<GitHubIssue>("/api/admin/connectors/github/issues/read", {
          method: "POST",
          body: JSON.stringify({ repo, number })
        });
        setReadResult(issue);
      } else {
        const pullRequest = await apiRequest<GitHubPullRequest>("/api/admin/connectors/github/pulls/read", {
          method: "POST",
          body: JSON.stringify({ repo, number })
        });
        setReadResult(pullRequest);
      }
      setNotice("GitHub resource read");
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setBusy(false);
    }
  }

  async function refreshFeishuConnector() {
    const [nextConnector, nextCredential, nextGroups, calls] = await Promise.all([
      apiRequest<FeishuConnector>("/api/admin/connectors/feishu"),
      apiRequest<FeishuCredential | null>("/api/admin/connectors/feishu/credential"),
      apiRequest<FeishuGroup[]>("/api/admin/connectors/feishu/groups"),
      apiRequest<ToolCall[]>("/api/admin/tools/calls")
    ]);
    setFeishuConnector(nextConnector);
    setFeishuCredential(nextCredential);
    setFeishuGroups(nextGroups);
    setFeishuCalls(calls.filter((call) => call.tool_code === "feishu_notify").slice(0, 8));
    if (nextGroups[0]) {
      setFeishuChatId(nextGroups[0].chat_id);
      setFeishuGroupName(nextGroups[0].name);
    }
  }

  async function bindFeishuCredential() {
    setBusy(true);
    setNotice(null);
    setError(null);
    try {
      const nextCredential = await apiRequest<FeishuCredential>("/api/admin/connectors/feishu/credential", {
        method: "POST",
        body: JSON.stringify({
          app_id: "cli_pivot_demo_app",
          app_secret: "pivot_demo_feishu_secret",
          scopes: ["im:message:send"]
        })
      });
      setFeishuCredential(nextCredential);
      setNotice("Feishu app credential bound");
      await refreshFeishuConnector();
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setBusy(false);
    }
  }

  async function saveFeishuGroup(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setNotice(null);
    setError(null);
    try {
      const group = await apiRequest<FeishuGroup>("/api/admin/connectors/feishu/groups", {
        method: "POST",
        body: JSON.stringify({
          name: feishuGroupName,
          chat_id: feishuChatId,
          message_template: "【Pivot Training】{{title}}: {{message}}",
          enabled: true,
          metadata: { purpose: "training_notification", mode: "mock" }
        })
      });
      setFeishuGroups((groups) => [group, ...groups.filter((item) => item.id !== group.id)]);
      setNotice("Feishu group config saved");
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setBusy(false);
    }
  }

  async function sendFeishuMessage(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setNotice(null);
    setError(null);
    try {
      const result = await apiRequest<FeishuSendResult>("/api/admin/connectors/feishu/send-message", {
        method: "POST",
        body: JSON.stringify({
          title: feishuTitle,
          message: feishuMessage,
          chat_id: feishuChatId,
          task_id: "00000000-0000-0000-0000-000000014101",
          user_id: "00000000-0000-0000-0000-000000009002",
          metadata: { surface: "admin_connectors" }
        })
      });
      setFeishuSendResult(result);
      setNotice(`Feishu message ${result.status}`);
      await refreshFeishuConnector();
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setBusy(false);
    }
  }

  return (
    <AdminShell eyebrow="M3 Connectors" title="Connectors">
      <section className="metric-grid overview-metrics" aria-label="Connector metrics">
        <div className="metric-card neutral">
          <span>GitHub</span>
          <strong>{connector?.provider ?? "--"}</strong>
        </div>
        <div className="metric-card good">
          <span>GitHub Credential</span>
          <strong>{credential ? "on" : "off"}</strong>
        </div>
        <div className="metric-card neutral">
          <span>Feishu</span>
          <strong>{feishuConnector?.enabled ? "on" : "--"}</strong>
        </div>
        <div className="metric-card warn">
          <span>Feishu Calls</span>
          <strong>{feishuCalls.length}</strong>
        </div>
      </section>

      {notice ? <div className="notice wide">{notice}</div> : null}
      {error ? <div className="notice error wide">{error}</div> : null}

      <section className="split-grid app-admin-grid">
        <div className="knowledge-form">
          <div className="form-heading">
            <Cable size={18} aria-hidden="true" />
            <h2>GitHub Connector</h2>
          </div>
          <div className="connector-summary">
            <span>{connector?.code ?? "github_connector"}</span>
            <strong>{connector?.auth_type ?? "user_token_or_github_app"}</strong>
            <span>{connector?.enabled ? "enabled" : "not ready"}</span>
          </div>
          <button className="secondary-action" disabled={busy} onClick={() => void refreshConnector()} type="button">
            <RefreshCw size={16} aria-hidden="true" />
            Refresh
          </button>
          <button className="secondary-action" disabled={busy} onClick={() => void bindCredential()} type="button">
            <KeyRound size={16} aria-hidden="true" />
            Bind demo credential
          </button>
          <pre className="json-preview">
            {JSON.stringify(
              credential
                ? { id: credential.id, auth_type: credential.auth_type, scopes: credential.scopes, token: credential.masked_value }
                : { credential: "not_bound" },
              null,
              2
            )}
          </pre>
        </div>

        <form className="knowledge-form" onSubmit={searchRepos}>
          <div className="form-heading">
            <Search size={18} aria-hidden="true" />
            <h2>Repo Search</h2>
          </div>
          <label className="field">
            Query
            <input value={query} onChange={(event) => setQuery(event.target.value)} />
          </label>
          <button className="secondary-action" disabled={busy || !credential} type="submit">
            <Search size={16} aria-hidden="true" />
            Search
          </button>
          <div className="connector-repo-list">
            {repos.map((item) => (
              <button
                className="repo-list-item"
                key={item.full_name}
                onClick={() => setRepo(item.full_name)}
                type="button"
              >
                <strong>{item.full_name}</strong>
                <span>{item.description}</span>
              </button>
            ))}
          </div>
        </form>
      </section>

      <section className="split-grid app-admin-grid">
        <form className="knowledge-form" onSubmit={readGitHubResource}>
          <div className="form-heading">
            <FileText size={18} aria-hidden="true" />
            <h2>Read</h2>
          </div>
          <label className="field">
            Mode
            <select value={readMode} onChange={(event) => setReadMode(event.target.value as typeof readMode)}>
              <option value="file">file</option>
              <option value="issue">issue</option>
              <option value="pull">pull request</option>
            </select>
          </label>
          <label className="field">
            Repo
            <input value={repo} onChange={(event) => setRepo(event.target.value)} />
          </label>
          {readMode === "file" ? (
            <label className="field">
              Path
              <input value={path} onChange={(event) => setPath(event.target.value)} />
            </label>
          ) : (
            <label className="field">
              Number
              <input min={1} type="number" value={number} onChange={(event) => setNumber(Number(event.target.value))} />
            </label>
          )}
          <button className="secondary-action" disabled={busy || !credential} type="submit">
            <GitBranch size={16} aria-hidden="true" />
            Read
          </button>
        </form>

        <section className="knowledge-form connector-read-result">
          <div className="form-heading">
            <FileText size={18} aria-hidden="true" />
            <h2>Result</h2>
          </div>
          <pre className="json-preview">{JSON.stringify(readResult ?? {}, null, 2)}</pre>
        </section>
      </section>

      <section className="split-grid app-admin-grid">
        <div className="knowledge-form">
          <div className="form-heading">
            <MessageSquare size={18} aria-hidden="true" />
            <h2>Feishu Connector</h2>
          </div>
          <div className="connector-summary">
            <span>{feishuConnector?.code ?? "feishu_connector"}</span>
            <strong>{feishuConnector?.auth_type ?? "app_credential"}</strong>
            <span>{feishuCredential ? "credential on" : "not bound"}</span>
          </div>
          <button className="secondary-action" disabled={busy} onClick={() => void refreshFeishuConnector()} type="button">
            <RefreshCw size={16} aria-hidden="true" />
            Refresh Feishu
          </button>
          <button className="secondary-action" disabled={busy} onClick={() => void bindFeishuCredential()} type="button">
            <KeyRound size={16} aria-hidden="true" />
            Bind app credential
          </button>
          <pre className="json-preview">
            {JSON.stringify(
              feishuCredential
                ? { id: feishuCredential.id, auth_type: feishuCredential.auth_type, scopes: feishuCredential.scopes, secret: feishuCredential.masked_value }
                : { credential: "not_bound", groups: feishuConnector?.group_count ?? 0 },
              null,
              2
            )}
          </pre>
        </div>

        <form className="knowledge-form" onSubmit={saveFeishuGroup}>
          <div className="form-heading">
            <Cable size={18} aria-hidden="true" />
            <h2>Group Config</h2>
          </div>
          <label className="field">
            Name
            <input value={feishuGroupName} onChange={(event) => setFeishuGroupName(event.target.value)} />
          </label>
          <label className="field">
            Chat ID
            <input value={feishuChatId} onChange={(event) => setFeishuChatId(event.target.value)} />
          </label>
          <button className="secondary-action" disabled={busy} type="submit">
            <MessageSquare size={16} aria-hidden="true" />
            Save group
          </button>
          <pre className="json-preview">{JSON.stringify(feishuGroups.slice(0, 3), null, 2)}</pre>
        </form>
      </section>

      <section className="split-grid app-admin-grid">
        <form className="knowledge-form" onSubmit={sendFeishuMessage}>
          <div className="form-heading">
            <Send size={18} aria-hidden="true" />
            <h2>Send Message</h2>
          </div>
          <label className="field">
            Title
            <input value={feishuTitle} onChange={(event) => setFeishuTitle(event.target.value)} />
          </label>
          <label className="field">
            Message
            <textarea value={feishuMessage} onChange={(event) => setFeishuMessage(event.target.value)} />
          </label>
          <button className="secondary-action" disabled={busy || !feishuCredential} type="submit">
            <Send size={16} aria-hidden="true" />
            Send mock
          </button>
          <pre className="json-preview">{JSON.stringify(feishuSendResult ?? {}, null, 2)}</pre>
        </form>

        <section className="knowledge-form connector-read-result">
          <div className="form-heading">
            <FileText size={18} aria-hidden="true" />
            <h2>Notification Calls</h2>
          </div>
          <pre className="json-preview">{JSON.stringify(feishuCalls, null, 2)}</pre>
        </section>
      </section>
    </AdminShell>
  );
}

async function apiRequest<T>(path: string, init: RequestInit = {}) {
  const headers = new Headers(init.headers);
  headers.set("x-pivot-tenant-id", TENANT_ID);
  headers.set("x-pivot-user-id", USER_ID);
  headers.set("x-pivot-role-codes", "customer_admin");
  if (init.body && !(init.body instanceof FormData)) {
    headers.set("content-type", "application/json");
  }

  const response = await fetch(`${API_URL}${path}`, {
    ...init,
    headers
  });
  const payload = (await response.json().catch(() => ({}))) as ApiEnvelope<T> & ApiErrorEnvelope;
  if (!response.ok) {
    throw new Error(payload.error?.message ?? response.statusText);
  }
  return payload.data;
}

function errorMessage(error: unknown) {
  return error instanceof Error ? error.message : "Request failed";
}
