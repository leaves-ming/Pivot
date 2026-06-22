"use client";

import { Cable, FileText, Play, RefreshCw, Search, ToggleLeft } from "lucide-react";
import { FormEvent, useEffect, useMemo, useState } from "react";
import { AdminShell } from "../components/admin-shell";

const API_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL ??
  process.env.NEXT_PUBLIC_PIVOT_API_URL ??
  process.env.NEXT_PUBLIC_PIVOT_BACKEND_URL ??
  "http://127.0.0.1:8080";
const TENANT_ID = "00000000-0000-0000-0000-000000000101";
const USER_ID = "00000000-0000-0000-0000-000000009001";

type ApiEnvelope<T> = { data: T };
type ApiErrorEnvelope = { error?: { code: string; message: string } };

type McpServer = {
  id: string;
  name: string;
  endpoint: string;
  masked_secret: string | null;
  enabled: boolean;
  tool_count: number;
  created_at: string;
  updated_at: string;
};

type McpTool = {
  id: string;
  mcp_server_id: string;
  server_name: string;
  name: string;
  schema: Record<string, unknown>;
  tool_registry_id: string | null;
  tool_code: string | null;
  discovered_at: string;
};

type CallResult = {
  result: {
    status: string;
    output: Record<string, unknown>;
    tool_call_id: string;
  };
  output: Record<string, unknown>;
};

export default function McpPage() {
  const [servers, setServers] = useState<McpServer[]>([]);
  const [tools, setTools] = useState<McpTool[]>([]);
  const [selectedServerId, setSelectedServerId] = useState("");
  const [selectedToolId, setSelectedToolId] = useState("");
  const [name, setName] = useState("Demo MCP Server");
  const [endpoint, setEndpoint] = useState("http://127.0.0.1:7090/mcp");
  const [secret, setSecret] = useState("pivot-mcp-secret");
  const [inputText, setInputText] = useState(JSON.stringify({ query: "training policy" }, null, 2));
  const [lastResult, setLastResult] = useState<CallResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const selectedServer = useMemo(
    () => servers.find((server) => server.id === selectedServerId) ?? servers[0] ?? null,
    [servers, selectedServerId]
  );
  const selectedTool = useMemo(
    () => tools.find((tool) => tool.id === selectedToolId) ?? tools[0] ?? null,
    [tools, selectedToolId]
  );

  useEffect(() => {
    void refreshAll();
  }, []);

  async function refreshAll() {
    setBusy(true);
    setError(null);
    try {
      const [nextServers, nextTools] = await Promise.all([
        apiRequest<McpServer[]>("/api/admin/mcp/servers"),
        apiRequest<McpTool[]>("/api/admin/mcp/tools")
      ]);
      setServers(nextServers);
      setTools(nextTools);
      setSelectedServerId((current) => current || nextServers[0]?.id || "");
      setSelectedToolId((current) => current || nextTools[0]?.id || "");
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setBusy(false);
    }
  }

  async function createServer(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setNotice(null);
    setError(null);
    try {
      const server = await apiRequest<McpServer>("/api/admin/mcp/servers", {
        method: "POST",
        body: JSON.stringify({ name, endpoint, secret, enabled: true })
      });
      setSelectedServerId(server.id);
      setNotice("MCP server registered");
      await refreshAll();
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setBusy(false);
    }
  }

  async function toggleServer(server: McpServer) {
    setBusy(true);
    setNotice(null);
    setError(null);
    try {
      await apiRequest(`/api/admin/mcp/servers/${server.id}/enable`, {
        method: "POST",
        body: JSON.stringify({ enabled: !server.enabled })
      });
      setNotice(server.enabled ? "MCP server disabled" : "MCP server enabled");
      await refreshAll();
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setBusy(false);
    }
  }

  async function discoverTools() {
    if (!selectedServer) return;
    setBusy(true);
    setNotice(null);
    setError(null);
    try {
      const discovered = await apiRequest<McpTool[]>(`/api/admin/mcp/servers/${selectedServer.id}/discover`, {
        method: "POST"
      });
      setTools(discovered);
      setSelectedToolId(discovered[0]?.id ?? "");
      setNotice(`Discovered ${discovered.length} MCP tools`);
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setBusy(false);
    }
  }

  async function callTool(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedTool) return;
    setBusy(true);
    setNotice(null);
    setError(null);
    try {
      const result = await apiRequest<CallResult>(`/api/admin/mcp/tools/${selectedTool.id}/call`, {
        method: "POST",
        body: JSON.stringify({
          input: parseJson(inputText, "MCP input"),
          approved_by: null
        })
      });
      setLastResult(result);
      setNotice(`MCP tool ${result.result.status}`);
      await refreshAll();
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setBusy(false);
    }
  }

  return (
    <AdminShell eyebrow="M3 MCP Gateway" title="MCP">
      <section className="metric-grid overview-metrics" aria-label="MCP metrics">
        <div className="metric-card neutral">
          <span>Servers</span>
          <strong>{servers.length}</strong>
        </div>
        <div className="metric-card good">
          <span>Enabled</span>
          <strong>{servers.filter((server) => server.enabled).length}</strong>
        </div>
        <div className="metric-card neutral">
          <span>Tools</span>
          <strong>{tools.length}</strong>
        </div>
        <div className="metric-card warn">
          <span>Registry</span>
          <strong>{tools.filter((tool) => tool.tool_registry_id).length}</strong>
        </div>
      </section>

      {notice ? <div className="notice wide">{notice}</div> : null}
      {error ? <div className="notice error wide">{error}</div> : null}

      <section className="split-grid app-admin-grid">
        <form className="knowledge-form" onSubmit={createServer}>
          <div className="form-heading">
            <Cable size={18} aria-hidden="true" />
            <h2>Server Registry</h2>
          </div>
          <label className="field">
            Name
            <input value={name} onChange={(event) => setName(event.target.value)} />
          </label>
          <label className="field">
            Endpoint
            <input value={endpoint} onChange={(event) => setEndpoint(event.target.value)} />
          </label>
          <label className="field">
            Secret
            <input value={secret} onChange={(event) => setSecret(event.target.value)} />
          </label>
          <button className="secondary-action" disabled={busy} type="submit">
            <Cable size={16} aria-hidden="true" />
            Register
          </button>
        </form>

        <section className="knowledge-form">
          <div className="form-heading">
            <FileText size={18} aria-hidden="true" />
            <h2>Servers</h2>
          </div>
          <button className="secondary-action" disabled={busy} onClick={() => void refreshAll()} type="button">
            <RefreshCw size={16} aria-hidden="true" />
            Refresh
          </button>
          <div className="connector-repo-list">
            {servers.map((server) => (
              <button className="repo-list-item" key={server.id} onClick={() => setSelectedServerId(server.id)} type="button">
                <strong>{server.name}</strong>
                <span>{server.enabled ? "enabled" : "disabled"} · {server.tool_count} tools</span>
              </button>
            ))}
          </div>
          {selectedServer ? (
            <div className="form-actions">
              <button className="secondary-action" disabled={busy} onClick={() => void toggleServer(selectedServer)} type="button">
                <ToggleLeft size={16} aria-hidden="true" />
                Toggle
              </button>
              <button className="secondary-action" disabled={busy} onClick={() => void discoverTools()} type="button">
                <Search size={16} aria-hidden="true" />
                Discover
              </button>
            </div>
          ) : null}
        </section>
      </section>

      <section className="split-grid app-admin-grid">
        <form className="knowledge-form" onSubmit={callTool}>
          <div className="form-heading">
            <Play size={18} aria-hidden="true" />
            <h2>Call Proxy</h2>
          </div>
          <label className="field">
            MCP Tool
            <select value={selectedTool?.id ?? ""} onChange={(event) => setSelectedToolId(event.target.value)}>
              {tools.map((tool) => (
                <option key={tool.id} value={tool.id}>
                  {tool.name}
                </option>
              ))}
            </select>
          </label>
          <textarea value={inputText} onChange={(event) => setInputText(event.target.value)} />
          <button className="primary-action" disabled={busy || !selectedTool} type="submit">
            <Play size={16} aria-hidden="true" />
            Call
          </button>
          <pre className="json-preview">{JSON.stringify(lastResult ?? selectedTool ?? {}, null, 2)}</pre>
        </form>

        <section className="knowledge-form connector-read-result">
          <div className="form-heading">
            <FileText size={18} aria-hidden="true" />
            <h2>Discovered Tools</h2>
          </div>
          <pre className="json-preview">{JSON.stringify(tools, null, 2)}</pre>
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

  const response = await fetch(`${API_URL}${path}`, { ...init, headers });
  const payload = (await response.json().catch(() => ({}))) as ApiEnvelope<T> & ApiErrorEnvelope;
  if (!response.ok) {
    throw new Error(payload.error?.message ?? response.statusText);
  }
  return payload.data;
}

function parseJson(value: string, label: string) {
  try {
    return JSON.parse(value) as Record<string, unknown>;
  } catch {
    throw new Error(`${label} must be valid JSON`);
  }
}

function errorMessage(error: unknown) {
  return error instanceof Error ? error.message : "Request failed";
}
