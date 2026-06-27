"use client";

import { FormEvent, useMemo, useState } from "react";

const apiUrl =
  process.env.NEXT_PUBLIC_API_BASE_URL ??
  process.env.NEXT_PUBLIC_PIVOT_API_URL ??
  process.env.NEXT_PUBLIC_PIVOT_BACKEND_URL ??
  "http://127.0.0.1:8080";
const tenantId = "00000000-0000-0000-0000-000000000101";
const userId = "00000000-0000-0000-0000-000000009003";
const roleCodes = "support_agent";

type ApiEnvelope<T> = {
  data: T;
};

type AgentTraceEvent = {
  id: string;
  sequence_no: number;
  event_type: string;
  step_id: string | null;
  payload: Record<string, unknown>;
  created_at: string;
};

type AgentRunSummary = {
  id: string;
  run_id: string;
  status: string;
  intent: string;
  output: Record<string, unknown>;
  final_answer: string | null;
  created_at: string;
};

type AgentRunDetail = {
  run: AgentRunSummary;
  trace: AgentTraceEvent[];
};

type CreateAgentRunResponse = {
  detail: AgentRunDetail;
  approval_request: {
    tool_code: string;
    risk_level: string;
    resume_token: string;
  } | null;
};

type Ticket = {
  id: string;
  customer: string;
  channel: string;
  priority: "normal" | "high";
  status: string;
  subject: string;
  message: string;
  history: string[];
};

const tickets: Ticket[] = [
  {
    id: "SUP-1842",
    customer: "Acme Retail",
    channel: "Email",
    priority: "high",
    status: "Needs reply",
    subject: "Billing export failed after plan change",
    message:
      "The finance team upgraded our plan this morning. Since then the invoice export returns an empty CSV.",
    history: [
      "Plan upgraded to Enterprise at 09:14.",
      "Billing export job failed twice in the last hour.",
      "Customer asked for a workaround before end of day."
    ]
  },
  {
    id: "SUP-1846",
    customer: "Northwind Ops",
    channel: "Chat",
    priority: "normal",
    status: "Open",
    subject: "SSO user cannot join workspace",
    message:
      "A new teammate signs in with SSO but lands on a blank workspace instead of the training app.",
    history: [
      "Tenant uses GitHub SSO.",
      "User was added to the employee group yesterday.",
      "No active incident is linked."
    ]
  },
  {
    id: "SUP-1851",
    customer: "Helio Support",
    channel: "Portal",
    priority: "normal",
    status: "Waiting triage",
    subject: "Knowledge answer missing source",
    message:
      "The assistant answered a policy question but did not include a citation in the response.",
    history: [
      "RAG answer returned two retrieval hits.",
      "Customer marked citation issue from the chat app.",
      "Dataset was updated last night."
    ]
  }
];

export default function CustomerServiceAgentHome() {
  const [selectedTicketId, setSelectedTicketId] = useState(tickets[0].id);
  const selectedTicket = useMemo(
    () => tickets.find((ticket) => ticket.id === selectedTicketId) ?? tickets[0],
    [selectedTicketId]
  );
  const [message, setMessage] = useState(selectedTicket.message);
  const [detail, setDetail] = useState<AgentRunDetail | null>(null);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  function selectTicket(ticket: Ticket) {
    setSelectedTicketId(ticket.id);
    setMessage(ticket.message);
    setDetail(null);
    setNotice(null);
    setError(null);
  }

  async function draftReply(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setNotice(null);
    setError(null);
    try {
      const response = await fetch(`${apiUrl}/api/agent/runs`, {
        method: "POST",
        headers: {
          "content-type": "application/json",
          "x-pivot-tenant-id": tenantId,
          "x-pivot-user-id": userId,
          "x-pivot-role-codes": roleCodes
        },
        body: JSON.stringify({
          agent_id: null,
          intent: "support_reply",
          input: supportPrompt(selectedTicket, message),
          tool_code: "knowledge_retrieval",
          tool_input: {
            query: `${selectedTicket.subject}\n${message}`,
            dataset_code: "support_knowledge"
          }
        })
      });
      const payload = (await response.json()) as
        | ApiEnvelope<CreateAgentRunResponse>
        | { error?: { message?: string } };
      if (!response.ok) {
        const message = "error" in payload ? payload.error?.message : null;
        throw new Error(message ?? "Agent run failed");
      }
      if (!("data" in payload)) {
        throw new Error("Agent run failed");
      }
      setDetail(payload.data.detail);
      setNotice(payload.data.approval_request ? "Approval required" : "Draft ready");
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Agent run failed");
    } finally {
      setBusy(false);
    }
  }

  const answer =
    detail?.run.final_answer ??
    stringOutput(detail?.run.output, "answer") ??
    stringOutput(detail?.run.output, "final_answer") ??
    "No draft yet.";

  return (
    <main className="support-shell">
      <aside className="queue-panel">
        <header className="panel-header">
          <span>Queue</span>
          <strong>{tickets.length}</strong>
        </header>
        <div className="ticket-list">
          {tickets.map((ticket) => (
            <button
              className={`ticket-row ${ticket.id === selectedTicket.id ? "active" : ""}`}
              key={ticket.id}
              onClick={() => selectTicket(ticket)}
              type="button"
            >
              <span className={`priority ${ticket.priority}`}>{ticket.priority}</span>
              <strong>{ticket.id}</strong>
              <span>{ticket.subject}</span>
            </button>
          ))}
        </div>
      </aside>

      <section className="work-panel">
        <header className="topbar">
          <div>
            <span className="eyebrow">{selectedTicket.customer}</span>
            <h1>{selectedTicket.subject}</h1>
          </div>
          <div className="status-strip">
            <span>{selectedTicket.channel}</span>
            <span>{selectedTicket.status}</span>
            <span>{detail?.run.status ?? "idle"}</span>
          </div>
        </header>

        {(notice || error) && <div className={`notice ${error ? "error" : ""}`}>{error ?? notice}</div>}

        <div className="workspace-grid">
          <section className="context-panel">
            <div className="panel-header">
              <span>Customer Message</span>
              <strong>{selectedTicket.id}</strong>
            </div>
            <form className="draft-form" onSubmit={draftReply}>
              <textarea
                aria-label="Customer message"
                onChange={(event) => setMessage(event.target.value)}
                rows={8}
                value={message}
              />
              <button disabled={busy || !message.trim()} type="submit">
                {busy ? "Drafting" : "Draft Reply"}
              </button>
            </form>
          </section>

          <section className="context-panel">
            <div className="panel-header">
              <span>Case History</span>
              <strong>{selectedTicket.history.length}</strong>
            </div>
            <div className="timeline">
              {selectedTicket.history.map((item) => (
                <div className="timeline-item" key={item}>
                  <span />
                  <p>{item}</p>
                </div>
              ))}
            </div>
          </section>

          <section className="draft-panel">
            <div className="panel-header">
              <span>Agent Draft</span>
              <strong>{detail?.run.intent ?? "support_reply"}</strong>
            </div>
            <p>{answer}</p>
          </section>

          <section className="trace-panel">
            <div className="panel-header">
              <span>Trace</span>
              <strong>{detail?.trace.length ?? 0}</strong>
            </div>
            <div className="trace-list">
              {detail?.trace.map((event) => (
                <div className="trace-row" key={event.id}>
                  <span>{event.sequence_no}</span>
                  <strong>{event.event_type}</strong>
                  <small>{event.step_id ?? "run"}</small>
                </div>
              )) ?? <p className="empty-state">No run selected.</p>}
            </div>
          </section>
        </div>
      </section>
    </main>
  );
}

function supportPrompt(ticket: Ticket, message: string) {
  return [
    `Ticket: ${ticket.id}`,
    `Customer: ${ticket.customer}`,
    `Subject: ${ticket.subject}`,
    `Priority: ${ticket.priority}`,
    `Message: ${message}`,
    `History: ${ticket.history.join(" | ")}`,
    "Draft a concise support reply, include next action, and flag escalation risk."
  ].join("\n");
}

function stringOutput(output: Record<string, unknown> | undefined, key: string) {
  const value = output?.[key];
  return typeof value === "string" && value.trim() ? value : null;
}
