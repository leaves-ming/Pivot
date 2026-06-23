"use client";

import { Image as ImageIcon, Play, RefreshCw, WandSparkles } from "lucide-react";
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

type MediaAsset = {
  id: string;
  media_job_id: string | null;
  storage_uri: string;
  mime_type: string | null;
  preview_url: string;
  metadata: Record<string, unknown>;
  created_at: string;
};

type MediaJob = {
  id: string;
  status: string;
  tool_call_id: string | null;
  tool_code: string | null;
  model_profile_id: string | null;
  model_name: string | null;
  prompt: string | null;
  asset_id: string | null;
  cost: string | null;
  latency_ms: number | null;
  policy_result: Record<string, unknown>;
  metadata: Record<string, unknown>;
  created_at: string;
  updated_at: string;
  asset: MediaAsset | null;
};

type CreateMediaResponse = {
  job: MediaJob;
};

export default function MediaPage() {
  const [jobs, setJobs] = useState<MediaJob[]>([]);
  const [prompt, setPrompt] = useState("Training reminder banner for secure password rotation");
  const [size, setSize] = useState("1024x1024");
  const [style, setStyle] = useState("quiet enterprise illustration");
  const [lastJob, setLastJob] = useState<MediaJob | null>(null);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const succeeded = useMemo(() => jobs.filter((job) => job.status === "succeeded").length, [jobs]);
  const totalCost = useMemo(
    () => jobs.reduce((sum, job) => sum + Number(job.cost ?? 0), 0).toFixed(4),
    [jobs]
  );
  const latestPreview = lastJob?.asset?.preview_url ?? jobs.find((job) => job.asset?.preview_url)?.asset?.preview_url;

  useEffect(() => {
    void refreshJobs();
  }, []);

  async function refreshJobs() {
    setBusy(true);
    setError(null);
    try {
      const nextJobs = await apiRequest<MediaJob[]>("/api/admin/media/jobs");
      setJobs(nextJobs);
      setLastJob((current) => current ?? nextJobs[0] ?? null);
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setBusy(false);
    }
  }

  async function generateImage(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setNotice(null);
    setError(null);
    try {
      const response = await apiRequest<CreateMediaResponse>("/api/admin/media/generate-image", {
        method: "POST",
        body: JSON.stringify({
          prompt,
          size,
          style,
          metadata: { source: "admin_media_page" }
        })
      });
      setLastJob(response.job);
      setNotice(`Media job ${response.job.status}`);
      await refreshJobs();
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setBusy(false);
    }
  }

  return (
    <AdminShell eyebrow="M3 Media Tool" title="Media Jobs">
      <section className="metric-grid overview-metrics" aria-label="Media metrics">
        <div className="metric-card neutral">
          <span>Jobs</span>
          <strong>{jobs.length}</strong>
        </div>
        <div className="metric-card good">
          <span>Succeeded</span>
          <strong>{succeeded}</strong>
        </div>
        <div className="metric-card warn">
          <span>Provider</span>
          <strong>mock</strong>
        </div>
        <div className="metric-card neutral">
          <span>Cost</span>
          <strong>{totalCost}</strong>
        </div>
      </section>

      {notice ? <div className="notice wide">{notice}</div> : null}
      {error ? <div className="notice error wide">{error}</div> : null}

      <section className="split-grid app-admin-grid">
        <form className="knowledge-form" onSubmit={generateImage}>
          <div className="form-heading">
            <WandSparkles size={18} aria-hidden="true" />
            <h2>Generate Image</h2>
          </div>
          <label className="field">
            Prompt
            <textarea rows={5} value={prompt} onChange={(event) => setPrompt(event.target.value)} />
          </label>
          <div className="form-row">
            <label className="field">
              Size
              <select value={size} onChange={(event) => setSize(event.target.value)}>
                <option value="512x512">512x512</option>
                <option value="768x768">768x768</option>
                <option value="1024x1024">1024x1024</option>
                <option value="1536x1024">1536x1024</option>
              </select>
            </label>
            <label className="field">
              Style
              <input value={style} onChange={(event) => setStyle(event.target.value)} />
            </label>
          </div>
          <button className="secondary-action" disabled={busy || prompt.trim().length === 0} type="submit">
            <Play size={16} aria-hidden="true" />
            Generate
          </button>
        </form>

        <section className="media-preview-panel">
          <div className="form-heading">
            <ImageIcon size={18} aria-hidden="true" />
            <h2>Preview</h2>
          </div>
          {latestPreview ? (
            <img alt="Generated media preview" src={`${API_URL}${latestPreview}`} />
          ) : (
            <div className="empty-state">No media asset yet</div>
          )}
          <dl className="media-detail-list">
            <div>
              <dt>Job</dt>
              <dd>{lastJob?.id ?? "--"}</dd>
            </div>
            <div>
              <dt>Model</dt>
              <dd>{lastJob?.model_name ?? "--"}</dd>
            </div>
            <div>
              <dt>Latency</dt>
              <dd>{lastJob?.latency_ms === null || lastJob?.latency_ms === undefined ? "--" : `${lastJob.latency_ms} ms`}</dd>
            </div>
          </dl>
        </section>
      </section>

      <section className="panel table-panel wide media-job-table">
        <div className="table-header">
          <h2>Media Job Audit</h2>
          <button className="icon-text-button" disabled={busy} onClick={() => void refreshJobs()} type="button">
            <RefreshCw size={16} aria-hidden="true" />
          </button>
        </div>
        <div className="data-table">
          <div className="data-row header">
            <span>Prompt</span>
            <span>Status</span>
            <span>Model</span>
            <span>Asset</span>
            <span>Latency</span>
            <span>Policy</span>
          </div>
          {jobs.map((job) => (
            <button className="data-row interactive media-row-button" key={job.id} onClick={() => setLastJob(job)} type="button">
              <span>
                <strong>{job.prompt ?? "Untitled media job"}</strong>
                <small>{job.id}</small>
              </span>
              <span className={`status-chip ${job.status}`}>{job.status}</span>
              <span>{job.model_name ?? "--"}</span>
              <span>{job.asset_id ?? "--"}</span>
              <span>{job.latency_ms === null ? "--" : `${job.latency_ms} ms`}</span>
              <span>{String(job.policy_result.status ?? "unknown")}</span>
            </button>
          ))}
        </div>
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
