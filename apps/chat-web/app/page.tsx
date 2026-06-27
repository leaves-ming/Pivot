"use client";

import { FormEvent, useMemo, useState } from "react";

const backendUrl =
  process.env.NEXT_PUBLIC_API_BASE_URL ??
  process.env.NEXT_PUBLIC_PIVOT_BACKEND_URL ??
  process.env.NEXT_PUBLIC_PIVOT_API_URL ??
  "http://127.0.0.1:8080";
const tenantId = "00000000-0000-0000-0000-000000000101";
const userId = "00000000-0000-0000-0000-000000009001";

type Citation = {
  index: number;
  label: string;
  document_title: string;
  section_path: string | null;
  page_no: number | null;
  snippet: string;
  sources: string[];
  rerank_score: number | null;
  hybrid_score: number;
};

type AskResponse = {
  question: string;
  answer: string;
  citations: Citation[];
  conversation_id: string;
  rag_run_id: string;
  trace_id: string;
  prompt_version: string;
  latency_ms: number;
  retrieval: {
    vector_status: string;
    returned_hit_count: number;
  };
};

type ApiEnvelope<T> = {
  data: T;
};

export default function ChatHome() {
  const [question, setQuestion] = useState("What is the leave policy?");
  const [answer, setAnswer] = useState<AskResponse | null>(null);
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [isAsking, setIsAsking] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [feedbackStatus, setFeedbackStatus] = useState<string | null>(null);

  const canSend = useMemo(
    () => question.trim().length > 0 && !isAsking,
    [isAsking, question],
  );

  async function ask(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!canSend) {
      return;
    }
    setIsAsking(true);
    setError(null);
    setFeedbackStatus(null);
    try {
      const response = await fetch(`${backendUrl}/api/admin/knowledge/ask`, {
        method: "POST",
        headers: {
          "content-type": "application/json",
          "x-pivot-tenant-id": tenantId,
          "x-pivot-user-id": userId,
        },
        body: JSON.stringify({
          question,
          conversation_id: conversationId,
          top_k: 5,
          rerank: true,
        }),
      });
      const payload = (await response.json()) as
        | ApiEnvelope<AskResponse>
        | { error: { message: string } };
      if (!response.ok) {
        throw new Error(
          "error" in payload ? payload.error.message : "Ask request failed",
        );
      }
      const data = (payload as ApiEnvelope<AskResponse>).data;
      setAnswer(data);
      setConversationId(data.conversation_id);
    } catch (requestError) {
      setError(
        requestError instanceof Error
          ? requestError.message
          : "Ask request failed",
      );
    } finally {
      setIsAsking(false);
    }
  }

  async function sendFeedback(type: "useful" | "citation_issue") {
    if (!answer) {
      return;
    }
    setFeedbackStatus("Saving feedback");
    try {
      const isUseful = type === "useful";
      const response = await fetch(
        `${backendUrl}/api/admin/knowledge/rag-runs/${answer.rag_run_id}/feedback?type=${type}`,
        {
          method: "POST",
          headers: {
            "content-type": "application/json",
            "x-pivot-tenant-id": tenantId,
            "x-pivot-user-id": userId,
          },
          body: JSON.stringify({
            useful: isUseful,
            citation_labels: answer.citations.map((citation) => citation.label),
            comment: isUseful
              ? "Chat feedback: useful answer."
              : "Chat feedback: citation issue.",
            metadata: { app: "chat-web" },
          }),
        },
      );
      if (!response.ok) {
        throw new Error("Feedback request failed");
      }
      setFeedbackStatus(isUseful ? "Marked useful" : "Citation issue saved");
    } catch (requestError) {
      setFeedbackStatus(
        requestError instanceof Error
          ? requestError.message
          : "Feedback request failed",
      );
    }
  }

  return (
    <main className="chat-shell">
      <section className="chat-main">
        <header className="topbar">
          <div>
            <h1>Knowledge Chat</h1>
            <p>Demo tenant</p>
          </div>
          <div className="status-strip" aria-label="RAG status">
            <span>{answer?.retrieval.vector_status ?? "idle"}</span>
            <span>{answer ? `${answer.latency_ms} ms` : "-- ms"}</span>
          </div>
        </header>

        <form className="ask-form" onSubmit={ask}>
          <textarea
            value={question}
            onChange={(event) => setQuestion(event.target.value)}
            rows={4}
            aria-label="Question"
          />
          <div className="form-actions">
            <button type="submit" disabled={!canSend}>
              {isAsking ? "Asking" : "Ask"}
            </button>
          </div>
        </form>

        {error ? <div className="error-banner">{error}</div> : null}

        <section className="answer-panel" aria-live="polite">
          <div className="panel-heading">
            <h2>Answer</h2>
            {answer ? <span>{answer.prompt_version}</span> : null}
          </div>
          <p className={answer ? "answer-text" : "empty-text"}>
            {answer?.answer ?? "No answer yet."}
          </p>
          {answer ? (
            <div className="feedback-row">
              <button type="button" onClick={() => sendFeedback("useful")}>
                Useful
              </button>
              <button
                type="button"
                className="secondary"
                onClick={() => sendFeedback("citation_issue")}
              >
                Citation issue
              </button>
              <span>{feedbackStatus}</span>
            </div>
          ) : null}
        </section>
      </section>

      <aside className="citation-panel">
        <div className="panel-heading">
          <h2>Citations</h2>
          <span>{answer?.citations.length ?? 0}</span>
        </div>
        <div className="citation-list">
          {answer?.citations.map((citation) => (
            <article key={`${citation.label}-${citation.document_title}`}>
              <div className="citation-title">
                <strong>{citation.label}</strong>
                <span>{citation.document_title}</span>
              </div>
              <p>{citation.snippet}</p>
              <div className="citation-meta">
                <span>{citation.section_path ?? "No section"}</span>
                <span>
                  {citation.page_no === null ? "No page" : `Page ${citation.page_no}`}
                </span>
              </div>
            </article>
          )) ?? <p className="empty-text">No citations.</p>}
        </div>
        {answer ? (
          <footer className="trace-footer">
            <span>Trace</span>
            <code>{answer.trace_id}</code>
          </footer>
        ) : null}
      </aside>
    </main>
  );
}
