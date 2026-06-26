"use client";

import { FormEvent, useEffect, useMemo, useState } from "react";
import {
  cancelAgentRun,
  createAgentRun,
  errorMessage,
  getAgentRun,
  listAgentRuns,
  resumeAgentRun,
  type AgentRunDetail,
  type AgentRunSummary,
  type ApprovalRequest,
} from "./api-client";
import {
  adminTraceHref,
  codePrompt,
  codeToolInput,
  latestObservationOutput,
  readFilePreview,
  repoSearchHits,
  type CodeAction,
} from "./agent-events";

const SELECTED_RUN_STORAGE_KEY = "pivot.agent_workspace.selected_run_id";

type WorkspaceMode = "agent" | "code";

const toolOptions = [
  { label: "Auto", value: "" },
  { label: "Knowledge", value: "knowledge_retrieval" },
  { label: "GitHub", value: "github_repo_search" },
  { label: "Read File", value: "github_read_file" },
  { label: "Feishu", value: "feishu_notify" },
  { label: "Media", value: "media_generate_image" },
  { label: "MCP", value: "mcp_registry_search" }
];

export default function AgentWorkspaceHome() {
  const [mode, setMode] = useState<WorkspaceMode>("agent");
  const [input, setInput] = useState("根据培训资料查找请假政策，并给出可追踪结果");
  const [toolCode, setToolCode] = useState("");
  const [toolInputText, setToolInputText] = useState("");
  const [codeAction, setCodeAction] = useState<CodeAction>("github_repo_search");
  const [codeRepo, setCodeRepo] = useState("pivot/ai-agent-foundation");
  const [codeReference, setCodeReference] = useState("main");
  const [codePath, setCodePath] = useState("README.md");
  const [codeQuery, setCodeQuery] = useState("agent runtime code_search planner");
  const [runs, setRuns] = useState<AgentRunSummary[]>([]);
  const [detail, setDetail] = useState<AgentRunDetail | null>(null);
  const [approval, setApproval] = useState<ApprovalRequest | null>(null);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const isWaiting = detail?.run.status === "waiting_approval";
  const statusClass = useMemo(() => detail?.run.status ?? "idle", [detail]);
  const observationOutput = latestObservationOutput(detail);
  const repoHits = repoSearchHits(observationOutput);
  const filePreview = readFilePreview(observationOutput);
  const traceHref = adminTraceHref(detail?.run ?? null);

  useEffect(() => {
    void loadRuns({ restoreSelection: true });
  }, []);

  async function loadRuns(options?: { restoreSelection?: boolean }) {
    try {
      const nextRuns = await listAgentRuns();
      setRuns(nextRuns);
      if (options?.restoreSelection) {
        const storedRunId = window.localStorage.getItem(SELECTED_RUN_STORAGE_KEY);
        const targetRunId = nextRuns.find((run) => run.id === storedRunId)?.id ?? nextRuns[0]?.id;
        if (targetRunId) {
          await openRun(targetRunId);
        }
      }
    } catch (requestError) {
      setError(errorMessage(requestError));
    }
  }

  async function openRun(agentRunId: string) {
    setBusy(true);
    setNotice(null);
    setError(null);
    try {
      const selected = await getAgentRun(agentRunId);
      setDetail(selected);
      setApproval(null);
      window.localStorage.setItem(SELECTED_RUN_STORAGE_KEY, selected.run.id);
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setBusy(false);
    }
  }

  async function createRun(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setNotice(null);
    setError(null);
    try {
      const payload = {
        agent_id: "training_agent",
        input,
        tool_code: toolCode || null,
        tool_input: toolInputText.trim() ? parseJson(toolInputText, "Tool input") : null
      };
      const response = await createAgentRun(payload);
      setDetail(response.detail);
      setApproval(response.approval_request);
      window.localStorage.setItem(SELECTED_RUN_STORAGE_KEY, response.detail.run.id);
      setNotice(response.approval_request ? "Waiting approval" : "Run completed");
      await loadRuns();
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setBusy(false);
    }
  }

  async function createCodeRun(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setNotice(null);
    setError(null);
    try {
      const payload = {
        agent_id: "training_agent",
        intent: "code_search",
        input: codePrompt(codeAction, codeRepo, codeReference, codePath, codeQuery),
        tool_code: codeAction,
        tool_input: codeToolInput(codeAction, codeRepo, codeReference, codePath, codeQuery)
      };
      const response = await createAgentRun(payload);
      setMode("code");
      setDetail(response.detail);
      setApproval(response.approval_request);
      window.localStorage.setItem(SELECTED_RUN_STORAGE_KEY, response.detail.run.id);
      setNotice(response.approval_request ? "Waiting approval" : "Code run completed");
      await loadRuns();
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setBusy(false);
    }
  }

  async function refreshRun() {
    if (!detail) {
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const refreshed = await getAgentRun(detail.run.id);
      setDetail(refreshed);
      await loadRuns();
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setBusy(false);
    }
  }

  async function resumeRun(approved: boolean) {
    if (!detail || !approval) {
      return;
    }
    setBusy(true);
    setNotice(null);
    setError(null);
    try {
      const response = await resumeAgentRun(detail.run.id, {
        approved,
        resume_token: approval.resume_token,
        note: approved ? "approved from workspace" : "rejected from workspace"
      });
      setDetail(response.detail);
      setApproval(null);
      setNotice(approved ? "Run resumed" : "Run rejected");
      await loadRuns();
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setBusy(false);
    }
  }

  async function cancelRun() {
    if (!detail) {
      return;
    }
    setBusy(true);
    setNotice(null);
    setError(null);
    try {
      const response = await cancelAgentRun(detail.run.id);
      setDetail(response.detail);
      setApproval(null);
      setNotice("Run cancelled");
      await loadRuns();
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="workspace">
      <aside className="sidebar">
        <div className="title-row">
          <div>
            <h1>Agent Workspace</h1>
            <div className="muted">{mode === "code" ? "Code Agent / read-only" : "training_agent"}</div>
          </div>
          <span className={`status ${statusClass}`}>{detail?.run.status ?? "idle"}</span>
        </div>

        <div className="mode-switch" role="tablist" aria-label="Workspace mode">
          <button
            className={mode === "agent" ? "active" : ""}
            onClick={() => setMode("agent")}
            role="tab"
            type="button"
          >
            Agent Run
          </button>
          <button
            className={mode === "code" ? "active" : ""}
            onClick={() => setMode("code")}
            role="tab"
            type="button"
          >
            Code Agent
          </button>
        </div>

        {mode === "agent" ? (
          <form className="form-grid" onSubmit={createRun}>
            <label>
              Input
              <textarea value={input} onChange={(event) => setInput(event.target.value)} />
            </label>

            <label>
              Tool
              <select value={toolCode} onChange={(event) => setToolCode(event.target.value)}>
                {toolOptions.map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </select>
            </label>

            <label>
              Tool Input
              <textarea
                className="json-input"
                value={toolInputText}
                onChange={(event) => setToolInputText(event.target.value)}
                placeholder='{"query":"training policy"}'
              />
            </label>

            <div className="toolbar">
              <button className="primary" disabled={busy || !input.trim()} type="submit">
                Run
              </button>
              <button disabled={busy || !detail} onClick={refreshRun} type="button">
                Refresh
              </button>
              <button className="danger" disabled={busy || !detail || !isWaiting} onClick={cancelRun} type="button">
                Cancel
              </button>
            </div>
          </form>
        ) : (
          <form className="form-grid code-form" onSubmit={createCodeRun}>
            <label>
              Action
              <select value={codeAction} onChange={(event) => setCodeAction(event.target.value as CodeAction)}>
                <option value="github_repo_search">Search repositories</option>
                <option value="github_read_file">Read file</option>
              </select>
            </label>

            <label>
              Repository
              <input value={codeRepo} onChange={(event) => setCodeRepo(event.target.value)} />
            </label>

            <label>
              Reference
              <input value={codeReference} onChange={(event) => setCodeReference(event.target.value)} />
            </label>

            {codeAction === "github_read_file" ? (
              <label>
                Path
                <input value={codePath} onChange={(event) => setCodePath(event.target.value)} />
              </label>
            ) : (
              <label>
                Query
                <textarea value={codeQuery} onChange={(event) => setCodeQuery(event.target.value)} />
              </label>
            )}

            <div className="readonly-banner">
              <strong>Read-only</strong>
              <span>Search and file read tools are low-risk auto-approved; write actions stay out of this POC.</span>
            </div>

            <div className="toolbar">
              <button
                className="primary"
                disabled={busy || !codeRepo.trim() || (codeAction === "github_read_file" ? !codePath.trim() : !codeQuery.trim())}
                type="submit"
              >
                Run Code Agent
              </button>
              <button disabled={busy || !detail} onClick={refreshRun} type="button">
                Refresh
              </button>
            </div>
          </form>
        )}

        {notice ? <div className="notice">{notice}</div> : null}
        {error ? <div className="error">{error}</div> : null}

        <section className="panel run-list-panel">
          <div className="title-row">
            <h2>Runs</h2>
            <span className="muted">{runs.length}</span>
          </div>
          <div className="run-list">
            {runs.map((run) => (
              <button
                className={`run-item ${detail?.run.id === run.id ? "selected" : ""}`}
                disabled={busy}
                key={run.id}
                onClick={() => openRun(run.id)}
                type="button"
              >
                <span>
                  <strong>{run.intent}</strong>
                  <small>{run.created_at}</small>
                </span>
                <span className={`status ${run.status}`}>{run.status}</span>
              </button>
            ))}
          </div>
        </section>
      </aside>

      <section className="content stack">
        {approval ? (
          <section className="panel">
            <div className="title-row">
              <div>
                <h2>Approval</h2>
                <div className="muted">
                  {approval.tool_code} / {approval.risk_level}
                </div>
              </div>
              <div className="approval-actions">
                <button disabled={busy} onClick={() => resumeRun(false)} type="button">
                  Reject
                </button>
                <button className="primary" disabled={busy} onClick={() => resumeRun(true)} type="button">
                  Approve
                </button>
              </div>
            </div>
            <pre>{JSON.stringify(approval.tool_input, null, 2)}</pre>
          </section>
        ) : null}

        <section className="code-results-grid">
          <section className="panel">
            <div className="title-row">
              <div>
                <h2>Code Context</h2>
                <div className="muted">
                  {repoHits.length ? `${repoHits.length} repositories` : filePreview ? filePreview.path : "No code output"}
                </div>
              </div>
              {detail?.run.intent === "code_search" ? <span className="status succeeded">code_search</span> : null}
            </div>
            {repoHits.length ? (
              <div className="repo-list">
                {repoHits.map((repo) => (
                  <article className="repo-card" key={repo.full_name ?? repo.description}>
                    <strong>{repo.full_name ?? "unknown repository"}</strong>
                    <span>{repo.private ? "private" : "public"} / {repo.default_branch ?? "main"}</span>
                    <p>{repo.description ?? "No description"}</p>
                  </article>
                ))}
              </div>
            ) : filePreview ? (
              <div className="file-preview">
                <div className="muted">
                  {filePreview.repo} / {filePreview.reference}
                </div>
                <pre>{filePreview.content}</pre>
              </div>
            ) : (
              <p className="muted">Run the Code Agent to collect repository context.</p>
            )}
          </section>

          <section className="panel">
            <div className="title-row">
              <h2>Tool Payload</h2>
              <span className="muted">latest observation</span>
            </div>
            {observationOutput ? <pre>{JSON.stringify(observationOutput, null, 2)}</pre> : <p className="muted">No observation yet.</p>}
          </section>
        </section>

        <section className="run-grid">
          <section className="panel">
            <div className="title-row">
              <div>
                <h2>Timeline</h2>
                <div className="muted">{detail ? `${detail.trace.length} events` : "No run"}</div>
              </div>
              <div className="timeline-actions">
                {traceHref ? (
                  <a href={traceHref} target="_blank" rel="noreferrer">
                    Trace
                  </a>
                ) : null}
                {detail ? <span className={`status ${detail.run.status}`}>{detail.run.intent}</span> : null}
              </div>
            </div>

            <div className="timeline">
              {detail?.trace.map((event) => (
                <article className="event" key={event.id}>
                  <span className="sequence">{event.sequence_no}</span>
                  <div>
                    <div className="event-type">{event.event_type}</div>
                    <div className="muted">{event.created_at}</div>
                    <pre>{JSON.stringify(event.payload, null, 2)}</pre>
                  </div>
                </article>
              ))}
            </div>
          </section>

          <section className="panel">
            <div className="title-row">
              <h2>Final Answer</h2>
              {detail ? <span className={`status ${detail.run.status}`}>{detail.run.status}</span> : null}
            </div>
            <p>{detail?.run.final_answer ?? "No final answer"}</p>
            {detail ? <pre>{JSON.stringify(detail.run.output, null, 2)}</pre> : null}
          </section>
        </section>
      </section>
    </main>
  );
}

function parseJson(value: string, label: string): Record<string, unknown> {
  try {
    const parsed = JSON.parse(value) as unknown;
    if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
      throw new Error(`${label} must be a JSON object`);
    }
    return parsed as Record<string, unknown>;
  } catch (error) {
    throw new Error(`${label}: ${error instanceof Error ? error.message : "invalid JSON"}`);
  }
}
