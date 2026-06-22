"use client";

import { Activity, RefreshCw } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { AdminShell } from "../components/admin-shell";
import { errorMessage } from "../../src/api/client";
import {
  cancelProviderCallLease,
  expireStaleProviderCallLeases,
  listProviderCallLeases
} from "../../src/api/agents";
import { getProductionConfigExport, getProductionReadiness } from "../../src/api/production";
import type { ProviderCallLeaseSummary } from "../../src/types/agent";
import type { ProductionConfigExport, ProductionReadinessReport } from "../../src/types/production";

export default function ProductionPage() {
  const [report, setReport] = useState<ProductionReadinessReport | null>(null);
  const [config, setConfig] = useState<ProductionConfigExport | null>(null);
  const [leases, setLeases] = useState<ProviderCallLeaseSummary[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const latestSoak = report?.soak_runs[0] ?? null;
  const failedChecks = useMemo(
    () => report?.checks.filter((check) => check.status !== "passed") ?? [],
    [report]
  );

  useEffect(() => {
    void refresh();
  }, []);

  async function refresh() {
    setBusy(true);
    setError(null);
    try {
      const [nextReport, nextLeases, nextConfig] = await Promise.all([
        getProductionReadiness(),
        listProviderCallLeases(),
        getProductionConfigExport()
      ]);
      setReport(nextReport);
      setLeases(nextLeases);
      setConfig(nextConfig);
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setBusy(false);
    }
  }

  async function expireStaleLeases() {
    setBusy(true);
    setError(null);
    try {
      await expireStaleProviderCallLeases();
      setLeases(await listProviderCallLeases());
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setBusy(false);
    }
  }

  async function cancelLease(leaseId: string) {
    setBusy(true);
    setError(null);
    try {
      await cancelProviderCallLease(leaseId);
      setLeases(await listProviderCallLeases());
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setBusy(false);
    }
  }

  return (
    <AdminShell eyebrow="M7 Production" title="Production Readiness">
      <section className="metric-grid overview-metrics" aria-label="Production readiness metrics">
        <div className={`metric-card ${report?.status === "ready" ? "good" : "warn"}`}>
          <span>Status</span>
          <strong>{report?.status ?? "--"}</strong>
        </div>
        <div className="metric-card neutral">
          <span>Checks</span>
          <strong>{report?.checks.length ?? 0}</strong>
        </div>
        <div className={failedChecks.length === 0 ? "metric-card good" : "metric-card warn"}>
          <span>Failed</span>
          <strong>{failedChecks.length}</strong>
        </div>
        <div className={latestSoak?.status === "passed" ? "metric-card good" : "metric-card neutral"}>
          <span>Soak</span>
          <strong>{latestSoak?.status ?? "--"}</strong>
        </div>
      </section>

      {error ? <div className="notice error wide">{error}</div> : null}

      <section className="split-grid app-admin-grid">
        <section className="knowledge-form">
          <div className="form-heading">
            <Activity size={18} aria-hidden="true" />
            <h2>Runtime Queue</h2>
          </div>
          <dl className="media-detail-list">
            <div>
              <dt>Agent Worker</dt>
              <dd>{config?.agent_worker_runtime.status ?? "--"}</dd>
            </div>
            <div>
              <dt>Backend</dt>
              <dd>{config?.queue_runtime.backend ?? "--"}</dd>
            </div>
            <div>
              <dt>Batch</dt>
              <dd>{config?.queue_runtime.batch_size ?? "--"}</dd>
            </div>
            <div>
              <dt>RabbitMQ</dt>
              <dd>{config?.queue_runtime.rabbitmq_adapter_status ?? "--"}</dd>
            </div>
          </dl>
        </section>

        <section className="knowledge-form">
          <div className="form-heading">
            <Activity size={18} aria-hidden="true" />
            <h2>Soak Run</h2>
          </div>
          <dl className="media-detail-list">
            <div>
              <dt>Started</dt>
              <dd>{latestSoak?.started_at ?? "--"}</dd>
            </div>
            <div>
              <dt>Observed</dt>
              <dd>{latestSoak ? `${latestSoak.observed_duration_seconds}s` : "--"}</dd>
            </div>
            <div>
              <dt>Required</dt>
              <dd>{latestSoak ? `${latestSoak.required_duration_seconds}s` : "--"}</dd>
            </div>
          </dl>
          <pre className="json-preview">{JSON.stringify(latestSoak?.report ?? {}, null, 2)}</pre>
        </section>

        <section className="panel table-panel wide">
          <div className="table-header">
            <h2>Readiness Checks</h2>
            <button className="icon-text-button" disabled={busy} onClick={() => void refresh()} type="button">
              <RefreshCw size={16} aria-hidden="true" />
            </button>
          </div>
          <div className="data-table">
            <div className="data-row header">
              <span>Check</span>
              <span>Severity</span>
              <span>Status</span>
              <span>Detail</span>
            </div>
            {(report?.checks ?? []).map((check) => (
              <div className="data-row" key={check.name}>
                <span>{check.name}</span>
                <span>{check.severity}</span>
                <span className={`status-chip ${check.status}`}>{check.status}</span>
                <span>{check.detail}</span>
              </div>
            ))}
          </div>
        </section>
      </section>

      <section className="panel table-panel wide">
        <div className="table-header">
          <h2>Runtime Leases</h2>
          <button className="icon-text-button" disabled={busy} onClick={() => void expireStaleLeases()} type="button">
            Expire stale
          </button>
        </div>
        <div className="data-table">
          <div className="data-row header">
            <span>Provider</span>
            <span>Status</span>
            <span>Expires</span>
            <span>Run</span>
            <span>Action</span>
          </div>
          {leases.map((lease) => (
            <div className="data-row" key={lease.id}>
              <span>
                <strong>{lease.provider_type}</strong>
                <small>{lease.provider_request_id ?? lease.model_profile_id ?? "local"}</small>
              </span>
              <span className={`status-chip ${lease.status}`}>{lease.status}</span>
              <span>{lease.expires_at}</span>
              <span>{lease.agent_run_id ?? lease.run_id}</span>
              <span>
                {lease.status === "active" || lease.status === "cancelling" ? (
                  <button className="link-button" disabled={busy} onClick={() => void cancelLease(lease.id)} type="button">
                    Cancel
                  </button>
                ) : (
                  "--"
                )}
              </span>
            </div>
          ))}
        </div>
      </section>

      <section className="panel table-panel wide">
        <div className="table-header">
          <h2>Rollout Policies</h2>
          <span>{report?.rollout_policies.length ?? 0}</span>
        </div>
        <div className="data-table">
          <div className="data-row header">
            <span>Target</span>
            <span>Status</span>
            <span>Strategy</span>
            <span>Traffic</span>
            <span>Stages</span>
          </div>
          {(report?.rollout_policies ?? []).map((policy) => (
            <div className="data-row" key={policy.id}>
              <span>
                <strong>{policy.target_name}</strong>
                <small>{policy.target_type}</small>
              </span>
              <span className={`status-chip ${policy.status}`}>{policy.status}</span>
              <span>{policy.strategy}</span>
              <span>
                {policy.current_percentage}% / {policy.target_percentage}%
              </span>
              <span>{policy.stage_count}</span>
            </div>
          ))}
        </div>
      </section>
    </AdminShell>
  );
}
