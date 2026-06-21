"use client";

import { FileJson, PackageCheck, RefreshCw, RotateCcw, ShieldCheck, ToggleLeft } from "lucide-react";
import { FormEvent, useEffect, useMemo, useState } from "react";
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

type PluginListItem = {
  id: string;
  code: string;
  name: string;
  publisher: string | null;
  latest_version_id: string | null;
  latest_version: string | null;
  installation_id: string | null;
  installed_version_id: string | null;
  installed_version: string | null;
  enabled: boolean | null;
  permission_grants: Record<string, unknown>;
  capability_count: number;
  created_at: string;
};

type PluginVersion = {
  id: string;
  plugin_id: string;
  version: string;
  manifest: Record<string, unknown>;
  capability_count: number;
  created_at: string;
};

type PluginCapability = {
  id: string;
  plugin_version_id: string;
  capability_type: string;
  capability_ref: string;
  manifest: Record<string, unknown>;
};

type PermissionReviewItem = {
  code: string;
  required: boolean;
  reason: string | null;
  risk_level: string;
};

type ValidationResult = {
  valid: boolean;
  errors: string[];
  permission_review: PermissionReviewItem[];
  capability_count: number;
  permission_grants: Record<string, unknown>;
};

type InstallResponse = {
  plugin: PluginListItem;
  version: PluginVersion;
  validation: ValidationResult;
};

type SchemaResponse = {
  schema: Record<string, unknown>;
  example: Record<string, unknown>;
};

const fallbackManifest = {
  schema_version: "plugin.v1",
  id: "training-reminder-plugin",
  name: "Training Reminder Plugin",
  version: "0.1.0",
  publisher: "Pivot",
  description: "Local plugin for sending audit-backed training reminders.",
  capabilities: [
    {
      capability_type: "tool",
      capability_ref: "feishu_notify",
      manifest: {
        operation: "send_message",
        connector: "feishu_connector"
      }
    }
  ],
  permissions: [
    {
      code: "ai:tool:feishu_notify",
      required: true,
      reason: "send training reminders to configured Feishu groups"
    }
  ]
};

export default function PluginsPage() {
  const [plugins, setPlugins] = useState<PluginListItem[]>([]);
  const [versions, setVersions] = useState<PluginVersion[]>([]);
  const [capabilities, setCapabilities] = useState<PluginCapability[]>([]);
  const [schema, setSchema] = useState<Record<string, unknown> | null>(null);
  const [selectedPluginId, setSelectedPluginId] = useState("");
  const [manifestText, setManifestText] = useState(JSON.stringify(fallbackManifest, null, 2));
  const [validation, setValidation] = useState<ValidationResult | null>(null);
  const [lastInstall, setLastInstall] = useState<InstallResponse | null>(null);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const selectedPlugin = useMemo(
    () => plugins.find((plugin) => plugin.id === selectedPluginId) ?? plugins[0] ?? null,
    [plugins, selectedPluginId]
  );

  useEffect(() => {
    void refreshAll();
  }, []);

  useEffect(() => {
    if (selectedPlugin) {
      void loadPluginDetails(selectedPlugin);
    }
  }, [selectedPlugin?.id]);

  async function refreshAll() {
    setBusy(true);
    setError(null);
    try {
      const [nextPlugins, schemaResponse] = await Promise.all([
        apiRequest<PluginListItem[]>("/api/admin/plugins"),
        apiRequest<SchemaResponse>("/api/admin/plugins/schema")
      ]);
      setPlugins(nextPlugins);
      setSchema(schemaResponse.schema);
      setManifestText(JSON.stringify(schemaResponse.example ?? fallbackManifest, null, 2));
      setSelectedPluginId((current) => current || nextPlugins[0]?.id || "");
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setBusy(false);
    }
  }

  async function loadPluginDetails(plugin: PluginListItem) {
    try {
      const nextVersions = await apiRequest<PluginVersion[]>(`/api/admin/plugins/${plugin.id}/versions`);
      setVersions(nextVersions);
      const versionId = plugin.installed_version_id ?? plugin.latest_version_id ?? nextVersions[0]?.id;
      if (versionId) {
        const nextCapabilities = await apiRequest<PluginCapability[]>(
          `/api/admin/plugins/versions/${versionId}/capabilities`
        );
        setCapabilities(nextCapabilities);
      } else {
        setCapabilities([]);
      }
      const manifest = nextVersions.find((version) => version.id === versionId)?.manifest ?? nextVersions[0]?.manifest;
      if (manifest) {
        setManifestText(JSON.stringify(manifest, null, 2));
      }
    } catch (requestError) {
      setError(errorMessage(requestError));
    }
  }

  async function validateManifest(event?: FormEvent<HTMLFormElement>) {
    event?.preventDefault();
    setBusy(true);
    setNotice(null);
    setError(null);
    try {
      const result = await apiRequest<ValidationResult>("/api/admin/plugins/validate", {
        method: "POST",
        body: JSON.stringify({ manifest: parseJson(manifestText, "Manifest") })
      });
      setValidation(result);
      setNotice(result.valid ? "Manifest valid" : "Manifest has review errors");
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setBusy(false);
    }
  }

  async function installLocalPlugin() {
    setBusy(true);
    setNotice(null);
    setError(null);
    try {
      const result = await apiRequest<InstallResponse>("/api/admin/plugins/install-local", {
        method: "POST",
        body: JSON.stringify({
          manifest: parseJson(manifestText, "Manifest"),
          enabled: true
        })
      });
      setLastInstall(result);
      setValidation(result.validation);
      setNotice(`Installed ${result.plugin.code}@${result.version.version}`);
      await refreshAll();
      setSelectedPluginId(result.plugin.id);
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setBusy(false);
    }
  }

  async function togglePlugin(plugin: PluginListItem) {
    if (!plugin.installation_id) {
      return;
    }
    setBusy(true);
    setNotice(null);
    setError(null);
    try {
      await apiRequest(`/api/admin/plugins/${plugin.id}/enable`, {
        method: "POST",
        body: JSON.stringify({ enabled: !plugin.enabled })
      });
      setNotice(plugin.enabled ? "Plugin disabled" : "Plugin enabled");
      await refreshAll();
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setBusy(false);
    }
  }

  async function rollbackPlugin(plugin: PluginListItem) {
    setBusy(true);
    setNotice(null);
    setError(null);
    try {
      const target = versions.find((version) => version.id !== plugin.installed_version_id);
      await apiRequest(`/api/admin/plugins/${plugin.id}/rollback`, {
        method: "POST",
        body: JSON.stringify({ version_id: target?.id ?? null })
      });
      setNotice("Rollback placeholder applied");
      await refreshAll();
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setBusy(false);
    }
  }

  return (
    <AdminShell eyebrow="M3 Plugin Manifest" title="Plugins">
      <section className="metric-grid overview-metrics" aria-label="Plugin metrics">
        <div className="metric-card neutral">
          <span>Plugins</span>
          <strong>{plugins.length}</strong>
        </div>
        <div className="metric-card good">
          <span>Installed</span>
          <strong>{plugins.filter((plugin) => plugin.installation_id).length}</strong>
        </div>
        <div className="metric-card neutral">
          <span>Versions</span>
          <strong>{versions.length}</strong>
        </div>
        <div className="metric-card warn">
          <span>Review</span>
          <strong>{validation?.permission_review.length ?? 0}</strong>
        </div>
      </section>

      {notice ? <div className="notice wide">{notice}</div> : null}
      {error ? <div className="notice error wide">{error}</div> : null}

      <section className="split-grid app-admin-grid">
        <div className="knowledge-form">
          <div className="form-heading">
            <PackageCheck size={18} aria-hidden="true" />
            <h2>Installed Plugins</h2>
          </div>
          <button className="secondary-action" disabled={busy} onClick={() => void refreshAll()} type="button">
            <RefreshCw size={16} aria-hidden="true" />
            Refresh
          </button>
          <div className="connector-repo-list">
            {plugins.map((plugin) => (
              <button
                className="repo-list-item"
                key={plugin.id}
                onClick={() => setSelectedPluginId(plugin.id)}
                type="button"
              >
                <strong>{plugin.code}</strong>
                <span>{plugin.installed_version ? `installed ${plugin.installed_version}` : "not installed"}</span>
              </button>
            ))}
          </div>
          {selectedPlugin ? (
            <div className="connector-summary">
              <span>{selectedPlugin.publisher ?? "local"}</span>
              <strong>{selectedPlugin.enabled ? "enabled" : "disabled"}</strong>
              <span>{selectedPlugin.capability_count} capabilities</span>
            </div>
          ) : null}
          <div className="form-actions">
            <button
              className="secondary-action"
              disabled={busy || !selectedPlugin?.installation_id}
              onClick={() => selectedPlugin && void togglePlugin(selectedPlugin)}
              type="button"
            >
              <ToggleLeft size={16} aria-hidden="true" />
              Toggle
            </button>
            <button
              className="secondary-action"
              disabled={busy || !selectedPlugin?.installation_id}
              onClick={() => selectedPlugin && void rollbackPlugin(selectedPlugin)}
              type="button"
            >
              <RotateCcw size={16} aria-hidden="true" />
              Rollback
            </button>
          </div>
        </div>

        <form className="knowledge-form" onSubmit={validateManifest}>
          <div className="form-heading">
            <FileJson size={18} aria-hidden="true" />
            <h2>Manifest</h2>
          </div>
          <textarea value={manifestText} onChange={(event) => setManifestText(event.target.value)} />
          <div className="form-actions">
            <button className="secondary-action" disabled={busy} type="submit">
              <ShieldCheck size={16} aria-hidden="true" />
              Validate
            </button>
            <button className="primary-action" disabled={busy} onClick={() => void installLocalPlugin()} type="button">
              <PackageCheck size={16} aria-hidden="true" />
              Install local
            </button>
          </div>
        </form>
      </section>

      <section className="split-grid app-admin-grid">
        <section className="knowledge-form connector-read-result">
          <div className="form-heading">
            <ShieldCheck size={18} aria-hidden="true" />
            <h2>Permission Review</h2>
          </div>
          <pre className="json-preview">
            {JSON.stringify(validation ?? { schema, last_install: lastInstall?.plugin.code ?? null }, null, 2)}
          </pre>
        </section>

        <section className="knowledge-form connector-read-result">
          <div className="form-heading">
            <PackageCheck size={18} aria-hidden="true" />
            <h2>Discovery</h2>
          </div>
          <pre className="json-preview">
            {JSON.stringify({ versions, capabilities }, null, 2)}
          </pre>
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
