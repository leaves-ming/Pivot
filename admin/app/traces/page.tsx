"use client";

import { Activity, RefreshCw } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { AdminShell } from "../components/admin-shell";
import { errorMessage } from "../../src/api/client";
import { getAgentRun, listAgentRuns } from "../../src/api/agents";
import type { AgentRunDetail, AgentRunSummary } from "../../src/types/agent";

export default function TracesPage() {
  const [runs, setRuns] = useState<AgentRunSummary[]>([]);
  const [detail, setDetail] = useState<AgentRunDetail | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const eventCounts = useMemo(
    () =>
      detail?.trace.reduce<Record<string, number>>((counts, event) => {
        counts[event.event_type] = (counts[event.event_type] ?? 0) + 1;
        return counts;
      }, {}) ?? {},
    [detail]
  );

  useEffect(() => {
    void refreshRuns();
  }, []);

  async function refreshRuns() {
    setBusy(true);
    setError(null);
    try {
      const nextRuns = await listAgentRuns();
      setRuns(nextRuns);
      if (!detail && nextRuns[0]) {
        await openRun(nextRuns[0].id);
      }
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setBusy(false);
    }
  }

  async function openRun(agentRunId: string) {
    setBusy(true);
    setError(null);
    try {
      const selected = await getAgentRun(agentRunId);
      setDetail(selected);
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setBusy(false);
    }
  }

  return (
    <AdminShell eyebrow="M4 Agent Runtime" title="Agent Traces">
      <section className="metric-grid overview-metrics" aria-label="Agent trace metrics">
        <div className="metric-card neutral">
          <span>Runs</span>
          <strong>{runs.length}</strong>
        </div>
        <div className="metric-card good">
          <span>Events</span>
          <strong>{detail?.trace.length ?? 0}</strong>
        </div>
        <div className="metric-card warn">
          <span>Waiting</span>
          <strong>{runs.filter((run) => run.status === "waiting_approval").length}</strong>
        </div>
        <div className="metric-card neutral">
          <span>Intent</span>
          <strong>{detail?.run.intent ?? "--"}</strong>
        </div>
      </section>

      {error ? <div className="notice error wide">{error}</div> : null}

      <section className="split-grid app-admin-grid">
        <section className="panel table-panel wide agent-run-table">
          <div className="table-header">
            <h2>Agent Runs</h2>
            <button className="icon-text-button" disabled={busy} onClick={() => void refreshRuns()} type="button">
              <RefreshCw size={16} aria-hidden="true" />
            </button>
          </div>
          <div className="data-table">
            <div className="data-row header">
              <span>Run</span>
              <span>Status</span>
              <span>Intent</span>
              <span>Created</span>
            </div>
            {runs.map((run) => (
              <button
                className={`data-row interactive ${detail?.run.id === run.id ? "active" : ""}`}
                disabled={busy}
                key={run.id}
                onClick={() => void openRun(run.id)}
                type="button"
              >
                <span>
                  <strong>{run.id}</strong>
                  <small>{run.run_id}</small>
                </span>
                <span className={`status-chip ${run.status}`}>{run.status}</span>
                <span>{run.intent}</span>
                <span>{run.created_at}</span>
              </button>
            ))}
          </div>
        </section>

        <section className="knowledge-form">
          <div className="form-heading">
            <Activity size={18} aria-hidden="true" />
            <h2>Trace Summary</h2>
          </div>
          <dl className="media-detail-list">
            <div>
              <dt>Agent Run</dt>
              <dd>{detail?.run.id ?? "--"}</dd>
            </div>
            <div>
              <dt>Run Graph</dt>
              <dd>{detail?.run.run_id ?? "--"}</dd>
            </div>
            <div>
              <dt>Final</dt>
              <dd>{detail?.run.final_answer ?? "--"}</dd>
            </div>
          </dl>
          <pre className="json-preview">{JSON.stringify(eventCounts, null, 2)}</pre>
        </section>
      </section>

      <section className="panel table-panel wide trace-table">
        <div className="table-header">
          <h2>Event Timeline</h2>
          <span>{detail?.trace.length ?? 0}</span>
        </div>
        <div className="data-table">
          <div className="data-row header">
            <span>#</span>
            <span>Event</span>
            <span>Step</span>
            <span>Payload</span>
          </div>
          {detail?.trace.map((event) => (
            <div className="data-row trace-row" key={event.id}>
              <span>{event.sequence_no}</span>
              <span>
                <strong>{event.event_type}</strong>
                <small>{event.created_at}</small>
              </span>
              <span>{event.step_id ?? "--"}</span>
              <pre className="json-preview">{JSON.stringify(event.payload, null, 2)}</pre>
            </div>
          ))}
        </div>
      </section>
    </AdminShell>
  );
}
