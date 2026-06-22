"use client";

import { AlertTriangle, FileText, RefreshCw, RotateCcw, Send, ToggleLeft, Webhook } from "lucide-react";
import { FormEvent, useEffect, useMemo, useState } from "react";
import { AdminShell } from "../components/admin-shell";

const API_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL ??
  process.env.NEXT_PUBLIC_PIVOT_API_URL ??
  process.env.NEXT_PUBLIC_PIVOT_BACKEND_URL ??
  "http://127.0.0.1:8080";
const TENANT_ID = "00000000-0000-0000-0000-000000000101";
const USER_ID = "00000000-0000-0000-0000-000000009001";
const DEMO_SECRET = "pivot-trigger-secret";

type ApiEnvelope<T> = { data: T };
type ApiErrorEnvelope = { error?: { code: string; message: string } };

type TriggerSummary = {
  id: string;
  source_type: string;
  masked_secret: string | null;
  route_target: Record<string, unknown>;
  idempotency_policy: Record<string, unknown>;
  enabled: boolean;
  event_count: number;
  created_at: string;
  updated_at: string;
};

type TriggerEvent = {
  id: string;
  trigger_id: string;
  idempotency_key: string | null;
  status: string;
  payload: Record<string, unknown>;
  target_job_id: string | null;
  retry_count: number;
  max_retries: number;
  error_message: string | null;
  metadata: Record<string, unknown>;
  dead_letter_at: string | null;
  created_at: string;
  updated_at: string;
};

type WebhookResult = {
  event_id: string;
  status: string;
  idempotency_key: string | null;
  target_job_id: string | null;
};

export default function TriggersPage() {
  const [triggers, setTriggers] = useState<TriggerSummary[]>([]);
  const [events, setEvents] = useState<TriggerEvent[]>([]);
  const [selectedTriggerId, setSelectedTriggerId] = useState("");
  const [sourceType, setSourceType] = useState("webhook.training.reminder");
  const [jobType, setJobType] = useState("parser_job");
  const [queue, setQueue] = useState("default");
  const [bodyText, setBodyText] = useState(
    JSON.stringify({ idempotency_key: "training-reminder-001", task_id: "00000000-0000-0000-0000-000000014101" }, null, 2)
  );
  const [lastResult, setLastResult] = useState<WebhookResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const selectedTrigger = useMemo(
    () => triggers.find((trigger) => trigger.id === selectedTriggerId) ?? triggers[0] ?? null,
    [selectedTriggerId, triggers]
  );

  useEffect(() => {
    void refreshAll();
  }, []);

  async function refreshAll() {
    setBusy(true);
    setError(null);
    try {
      const [nextTriggers, nextEvents] = await Promise.all([
        apiRequest<TriggerSummary[]>("/api/admin/triggers"),
        apiRequest<TriggerEvent[]>("/api/admin/triggers/events")
      ]);
      setTriggers(nextTriggers);
      setEvents(nextEvents);
      setSelectedTriggerId((current) => current || nextTriggers[0]?.id || "");
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setBusy(false);
    }
  }

  async function createTrigger(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setNotice(null);
    setError(null);
    try {
      const trigger = await apiRequest<TriggerSummary>("/api/admin/triggers", {
        method: "POST",
        body: JSON.stringify({
          source_type: sourceType,
          signature_secret: DEMO_SECRET,
          route_target: {
            target_type: "job",
            job_type: jobType,
            queue,
            agent_id: null
          },
          idempotency_policy: {
            header: "x-pivot-idempotency-key",
            payload_field: "idempotency_key",
            ttl_seconds: 86400
          },
          enabled: true
        })
      });
      setSelectedTriggerId(trigger.id);
      setNotice("Trigger created");
      await refreshAll();
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setBusy(false);
    }
  }

  async function toggleTrigger(trigger: TriggerSummary) {
    setBusy(true);
    setNotice(null);
    setError(null);
    try {
      await apiRequest(`/api/admin/triggers/${trigger.id}/enable`, {
        method: "POST",
        body: JSON.stringify({ enabled: !trigger.enabled })
      });
      setNotice(trigger.enabled ? "Trigger disabled" : "Trigger enabled");
      await refreshAll();
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setBusy(false);
    }
  }

  async function sendWebhook(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedTrigger) return;
    setBusy(true);
    setNotice(null);
    setError(null);
    try {
      const body = JSON.stringify(parseJson(bodyText, "Webhook payload"));
      const signature = await signPayload(DEMO_SECRET, body);
      const result = await apiRequest<WebhookResult>(`/api/triggers/${selectedTrigger.id}/webhook`, {
        method: "POST",
        headers: {
          "x-pivot-signature": signature,
          "x-pivot-idempotency-key": String(parseJson(bodyText, "Webhook payload").idempotency_key ?? "")
        },
        body
      });
      setLastResult(result);
      setNotice(`Webhook ${result.status}`);
      await refreshAll();
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setBusy(false);
    }
  }

  async function retryEvent(event: TriggerEvent) {
    setBusy(true);
    setNotice(null);
    setError(null);
    try {
      await apiRequest(`/api/admin/triggers/events/${event.id}/retry`, { method: "POST" });
      setNotice("Trigger event retried");
      await refreshAll();
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setBusy(false);
    }
  }

  async function deadLetterEvent(event: TriggerEvent) {
    setBusy(true);
    setNotice(null);
    setError(null);
    try {
      await apiRequest(`/api/admin/triggers/events/${event.id}/dead-letter`, { method: "POST" });
      setNotice("Trigger event moved to dead letter");
      await refreshAll();
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setBusy(false);
    }
  }

  return (
    <AdminShell eyebrow="M3 Trigger Registry" title="Triggers">
      <section className="metric-grid overview-metrics" aria-label="Trigger metrics">
        <div className="metric-card neutral">
          <span>Triggers</span>
          <strong>{triggers.length}</strong>
        </div>
        <div className="metric-card good">
          <span>Enabled</span>
          <strong>{triggers.filter((trigger) => trigger.enabled).length}</strong>
        </div>
        <div className="metric-card neutral">
          <span>Events</span>
          <strong>{events.length}</strong>
        </div>
        <div className="metric-card warn">
          <span>Dead</span>
          <strong>{events.filter((event) => event.status === "dead_letter").length}</strong>
        </div>
      </section>

      {notice ? <div className="notice wide">{notice}</div> : null}
      {error ? <div className="notice error wide">{error}</div> : null}

      <section className="split-grid app-admin-grid">
        <form className="knowledge-form" onSubmit={createTrigger}>
          <div className="form-heading">
            <Webhook size={18} aria-hidden="true" />
            <h2>Create Trigger</h2>
          </div>
          <label className="field">
            Source
            <input value={sourceType} onChange={(event) => setSourceType(event.target.value)} />
          </label>
          <label className="field">
            Job type
            <input value={jobType} onChange={(event) => setJobType(event.target.value)} />
          </label>
          <label className="field">
            Queue
            <input value={queue} onChange={(event) => setQueue(event.target.value)} />
          </label>
          <button className="secondary-action" disabled={busy} type="submit">
            <Webhook size={16} aria-hidden="true" />
            Create
          </button>
        </form>

        <section className="knowledge-form">
          <div className="form-heading">
            <FileText size={18} aria-hidden="true" />
            <h2>Registry</h2>
          </div>
          <button className="secondary-action" disabled={busy} onClick={() => void refreshAll()} type="button">
            <RefreshCw size={16} aria-hidden="true" />
            Refresh
          </button>
          <div className="connector-repo-list">
            {triggers.map((trigger) => (
              <button className="repo-list-item" key={trigger.id} onClick={() => setSelectedTriggerId(trigger.id)} type="button">
                <strong>{trigger.source_type}</strong>
                <span>{trigger.enabled ? "enabled" : "disabled"} · {trigger.event_count} events</span>
              </button>
            ))}
          </div>
          {selectedTrigger ? (
            <div className="form-actions">
              <button className="secondary-action" disabled={busy} onClick={() => void toggleTrigger(selectedTrigger)} type="button">
                <ToggleLeft size={16} aria-hidden="true" />
                Toggle
              </button>
            </div>
          ) : null}
        </section>
      </section>

      <section className="split-grid app-admin-grid">
        <form className="knowledge-form" onSubmit={sendWebhook}>
          <div className="form-heading">
            <Send size={18} aria-hidden="true" />
            <h2>Webhook Smoke</h2>
          </div>
          <textarea value={bodyText} onChange={(event) => setBodyText(event.target.value)} />
          <button className="primary-action" disabled={busy || !selectedTrigger} type="submit">
            <Send size={16} aria-hidden="true" />
            Send signed
          </button>
          <pre className="json-preview">{JSON.stringify(lastResult ?? selectedTrigger ?? {}, null, 2)}</pre>
        </form>

        <section className="knowledge-form connector-read-result">
          <div className="form-heading">
            <AlertTriangle size={18} aria-hidden="true" />
            <h2>Events</h2>
          </div>
          <div className="connector-repo-list">
            {events.slice(0, 8).map((event) => (
              <article className="repo-list-item" key={event.id}>
                <strong>{event.status}</strong>
                <span>{event.idempotency_key ?? event.id}</span>
                <div className="form-actions">
                  <button className="secondary-action" disabled={busy} onClick={() => void retryEvent(event)} type="button">
                    <RotateCcw size={14} aria-hidden="true" />
                    Retry
                  </button>
                  <button className="secondary-action" disabled={busy} onClick={() => void deadLetterEvent(event)} type="button">
                    <AlertTriangle size={14} aria-hidden="true" />
                    Dead
                  </button>
                </div>
              </article>
            ))}
          </div>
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

async function signPayload(secret: string, body: string) {
  const key = await crypto.subtle.importKey(
    "raw",
    new TextEncoder().encode(secret),
    { name: "HMAC", hash: "SHA-256" },
    false,
    ["sign"]
  );
  const signature = await crypto.subtle.sign("HMAC", key, new TextEncoder().encode(body));
  return `sha256=${Array.from(new Uint8Array(signature))
    .map((byte) => byte.toString(16).padStart(2, "0"))
    .join("")}`;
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
