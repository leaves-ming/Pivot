"use client";

import { FormEvent, useEffect, useMemo, useState } from "react";
import {
  askTrainingTask,
  createQuizAttempt,
  errorMessage,
  generateTrainingQuiz,
  getTrainingTask,
  getTrainingWorkspace,
  recordTrainingCitationClick,
  sendTrainingRagFeedback,
  startTrainingTask,
  submitTrainingQuizAttempt,
  type LearningRecord,
  type NotificationStatus,
  type QuizAttempt,
  type QuizQuestion,
  type QuizSubmissionResult,
  type RagAnswer,
  type TrainingTask,
  type TrainingTaskDetail,
  type Workspace,
} from "./api-client";

type ViewId = "tasks" | "ask" | "quiz" | "records" | "notifications";

export default function TrainingHome() {
  const [workspace, setWorkspace] = useState<Workspace | null>(null);
  const [selectedTaskId, setSelectedTaskId] = useState("");
  const [taskDetail, setTaskDetail] = useState<TrainingTaskDetail | null>(null);
  const [activeView, setActiveView] = useState<ViewId>("tasks");
  const [question, setQuestion] = useState("What training is required for password rotation?");
  const [answer, setAnswer] = useState<RagAnswer | null>(null);
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [quizAttempt, setQuizAttempt] = useState<QuizAttempt | null>(null);
  const [quizAnswers, setQuizAnswers] = useState<Record<string, string[]>>({});
  const [quizResult, setQuizResult] = useState<QuizSubmissionResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const selectedTask = useMemo(
    () => workspace?.tasks.find((task) => task.id === selectedTaskId) ?? null,
    [selectedTaskId, workspace?.tasks],
  );
  const appName = workspace?.app.brand_config.name ?? workspace?.app.name ?? "Pivot Training";
  const logoText = workspace?.app.brand_config.logo_text ?? "NT";
  const brandColor = workspace?.app.brand_config.primary_color ?? "#20625d";
  const accentColor = workspace?.app.brand_config.accent_color ?? "#9a5b00";
  const canAsk = Boolean(selectedTaskId && question.trim() && !busy);

  useEffect(() => {
    void refreshWorkspace();
  }, []);

  useEffect(() => {
    if (selectedTaskId) {
      void refreshTask(selectedTaskId);
    } else {
      setTaskDetail(null);
    }
  }, [selectedTaskId]);

  async function refreshWorkspace() {
    setBusy(true);
    setError(null);
    try {
      const nextWorkspace = await getTrainingWorkspace();
      setWorkspace(nextWorkspace);
      setSelectedTaskId((current) => current || nextWorkspace.tasks[0]?.id || "");
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setBusy(false);
    }
  }

  async function refreshTask(taskId = selectedTaskId) {
    if (!taskId) {
      return;
    }
    setError(null);
    try {
      const detail = await getTrainingTask(taskId);
      setTaskDetail(detail);
      setQuizAttempt(detail.quiz?.latest_attempt ?? null);
      setQuizAnswers({});
      setQuizResult(null);
    } catch (requestError) {
      setError(errorMessage(requestError));
    }
  }

  async function startTask() {
    if (!selectedTaskId) {
      return;
    }
    setBusy(true);
    setNotice(null);
    setError(null);
    try {
      await startTrainingTask(selectedTaskId);
      setNotice("学习已开始");
      await refreshWorkspace();
      await refreshTask(selectedTaskId);
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setBusy(false);
    }
  }

  async function ask(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!canAsk) {
      return;
    }
    setBusy(true);
    setNotice(null);
    setError(null);
    try {
      const response = await askTrainingTask(selectedTaskId, {
        question,
        conversation_id: conversationId,
        top_k: 5,
        rerank: true,
      });
      setAnswer(response.rag);
      setConversationId(response.rag.conversation_id);
      setNotice("回答已生成");
      await refreshWorkspace();
      await refreshTask(selectedTaskId);
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setBusy(false);
    }
  }

  async function sendRagFeedback(type: "useful" | "citation_issue") {
    if (!answer || !selectedTaskId) {
      return;
    }
    setNotice(null);
    setError(null);
    try {
      await sendTrainingRagFeedback(selectedTaskId, answer.rag_run_id, {
          feedback_type: type,
          useful: type === "useful",
          citation_labels: answer.citations.map((citation) => citation.label),
          comment: type === "useful" ? "Training answer useful." : "Training citation issue.",
          metadata: { app: "training-web" },
      });
      setNotice(type === "useful" ? "已标记有用" : "引用问题已记录");
    } catch (requestError) {
      setError(errorMessage(requestError));
    }
  }

  async function recordCitationClick() {
    if (!selectedTaskId) {
      return;
    }
    try {
      await recordTrainingCitationClick(selectedTaskId);
      await refreshWorkspace();
      await refreshTask(selectedTaskId);
    } catch (requestError) {
      setError(errorMessage(requestError));
    }
  }

  async function beginQuiz() {
    if (!selectedTaskId) {
      return;
    }
    setBusy(true);
    setNotice(null);
    setError(null);
    try {
      const attempt = await createQuizAttempt(selectedTaskId);
      setQuizAttempt(attempt);
      setNotice("测验已领取");
      await refreshTask(selectedTaskId);
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setBusy(false);
    }
  }

  async function generateQuiz() {
    if (!selectedTaskId) {
      return;
    }
    setBusy(true);
    setNotice(null);
    setError(null);
    try {
      const generated = await generateTrainingQuiz(selectedTaskId, {
        topic: selectedTask?.title ?? "training policy",
        difficulty: "basic",
        count: 5,
        question_types: ["single_choice", "multiple_choice", "true_false"],
      });
      setNotice(`已生成 ${generated.question_count} 道题`);
      await refreshWorkspace();
      await refreshTask(selectedTaskId);
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setBusy(false);
    }
  }

  function updateQuizAnswer(question: QuizQuestion, optionId: string) {
    setQuizAnswers((current) => {
      const existing = current[question.id] ?? [];
      if (question.question_type === "multiple_choice") {
        const next = existing.includes(optionId)
          ? existing.filter((id) => id !== optionId)
          : [...existing, optionId];
        return { ...current, [question.id]: next };
      }
      return { ...current, [question.id]: [optionId] };
    });
  }

  async function submitQuiz() {
    if (!selectedTaskId || !taskDetail?.quiz) {
      return;
    }
    setBusy(true);
    setNotice(null);
    setError(null);
    try {
      const attempt =
        quizAttempt?.status === "in_progress"
          ? quizAttempt
          : await createQuizAttempt(selectedTaskId);
      const result = await submitTrainingQuizAttempt(attempt.id, {
        answers: taskDetail.quiz.questions.map((question) => ({
          question_id: question.id,
          answer: quizAnswers[question.id] ?? [],
        })),
      });
      setQuizResult(result);
      setQuizAttempt(result.attempt);
      setNotice(result.attempt.passed ? "测验通过" : "测验已提交");
      await refreshWorkspace();
      await refreshTask(selectedTaskId);
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setBusy(false);
    }
  }

  return (
    <main
      className="training-shell"
      style={
        {
          "--brand": brandColor,
          "--accent": accentColor,
        } as React.CSSProperties
      }
    >
      <aside className="workspace-nav" aria-label="Training workspace">
        <div className="brand-block">
          <div className="brand-mark">{logoText}</div>
          <div>
            <h1>{appName}</h1>
            <p>{workspace?.app.published_version ?? "draft"}</p>
          </div>
        </div>
        <nav>
          {[
            ["tasks", "学习任务"],
            ["ask", "资料问答"],
            ["quiz", "测验"],
            ["records", "学习记录"],
            ["notifications", "通知"],
          ].map(([id, label]) => (
            <button
              className={activeView === id ? "nav-button active" : "nav-button"}
              key={id}
              type="button"
              onClick={() => setActiveView(id as ViewId)}
            >
              {label}
            </button>
          ))}
        </nav>
      </aside>

      <section className="training-main">
        <section className="task-strip">
          <Metric label="待学习" value={workspace?.stats.pending_tasks ?? 0} />
          <Metric label="待测验" value={workspace?.stats.pending_quizzes ?? 0} />
          <Metric label="已完成" value={workspace?.stats.completed_tasks ?? 0} />
          <Metric label="问答次数" value={workspace?.stats.qa_count ?? 0} />
        </section>

        {error ? <div className="error-banner">{error}</div> : null}
        {notice ? <div className="notice-banner">{notice}</div> : null}

        <section className="workspace-grid">
          <aside className="task-list" aria-label="Training tasks">
            <div className="section-header">
              <h2>任务</h2>
              <button type="button" className="secondary small" onClick={() => void refreshWorkspace()}>
                刷新
              </button>
            </div>
            {workspace?.tasks.map((task) => (
              <button
                className={selectedTaskId === task.id ? "task-row selected" : "task-row"}
                key={task.id}
                type="button"
                onClick={() => setSelectedTaskId(task.id)}
              >
                <span>{task.title}</span>
                <strong>{task.progress.progress_percent}%</strong>
              </button>
            )) ?? <p className="empty-text">暂无任务</p>}
          </aside>

          <section className="work-surface">
            {activeView === "tasks" ? (
              <TaskPanel detail={taskDetail} selectedTask={selectedTask} busy={busy} onStart={startTask} />
            ) : null}

            {activeView === "ask" ? (
              <AskPanel
                answer={answer}
                busy={busy}
                canAsk={canAsk}
                question={question}
                retrievalStatus={answer?.retrieval.vector_status ?? "idle"}
                onAsk={ask}
                onQuestionChange={setQuestion}
                onCitationClick={recordCitationClick}
                onFeedback={sendRagFeedback}
              />
            ) : null}

            {activeView === "quiz" ? (
              <QuizPanel
                busy={busy}
                detail={taskDetail}
                quizAnswers={quizAnswers}
                quizAttempt={quizAttempt}
                quizResult={quizResult}
                onBegin={beginQuiz}
                onGenerate={generateQuiz}
                onSubmit={submitQuiz}
                onUpdateAnswer={updateQuizAnswer}
              />
            ) : null}

            {activeView === "records" ? <RecordsPanel records={workspace?.records ?? []} /> : null}

            {activeView === "notifications" ? (
              <NotificationsPanel notifications={workspace?.notifications ?? []} />
            ) : null}
          </section>
        </section>
      </section>
    </main>
  );
}

function Metric({ label, value }: { label: string; value: number }) {
  return (
    <div>
      <span>{label}</span>
      <strong>{value}</strong>
    </div>
  );
}

function TaskPanel({
  detail,
  selectedTask,
  busy,
  onStart,
}: {
  detail: TrainingTaskDetail | null;
  selectedTask: TrainingTask | null;
  busy: boolean;
  onStart: () => void;
}) {
  if (!selectedTask) {
    return <EmptyPanel title="学习任务" />;
  }

  return (
    <section className="panel detail-panel">
      <div className="section-header">
        <div>
          <h2>{selectedTask.title}</h2>
          <p>{formatDate(selectedTask.due_at)}</p>
        </div>
        <button type="button" disabled={busy} onClick={onStart}>
          开始学习
        </button>
      </div>
      {selectedTask.description ? <p className="task-description">{selectedTask.description}</p> : null}
      <div className="progress-track" aria-label="Learning progress">
        <span style={{ width: `${selectedTask.progress.progress_percent}%` }} />
      </div>
      <div className="detail-grid">
        <Metric label="资料" value={selectedTask.material_count} />
        <Metric label="测验" value={selectedTask.quiz_count} />
        <Metric label="问答" value={selectedTask.progress.qa_count} />
        <Metric label="引用" value={selectedTask.progress.citation_click_count} />
      </div>
      <div className="material-list">
        {detail?.materials.map((material) => (
          <article key={material.id}>
            <strong>{material.title ?? material.dataset_name}</strong>
            <span>{material.dataset_name}</span>
          </article>
        )) ?? <p className="empty-text">暂无资料</p>}
      </div>
    </section>
  );
}

function AskPanel({
  answer,
  busy,
  canAsk,
  question,
  retrievalStatus,
  onAsk,
  onQuestionChange,
  onCitationClick,
  onFeedback,
}: {
  answer: RagAnswer | null;
  busy: boolean;
  canAsk: boolean;
  question: string;
  retrievalStatus: string;
  onAsk: (event: FormEvent<HTMLFormElement>) => void;
  onQuestionChange: (value: string) => void;
  onCitationClick: () => void;
  onFeedback: (type: "useful" | "citation_issue") => void;
}) {
  return (
    <section className="qa-surface">
      <div className="panel qa-panel">
        <header className="section-header">
          <div>
            <h2>资料问答</h2>
            <p>{retrievalStatus}</p>
          </div>
          <span>{answer ? `${answer.latency_ms} ms` : "-- ms"}</span>
        </header>

        <form className="question-form" onSubmit={onAsk}>
          <textarea
            value={question}
            onChange={(event) => onQuestionChange(event.target.value)}
            rows={4}
            aria-label="Question"
          />
          <div className="form-row">
            <button type="submit" disabled={!canAsk || busy}>
              {busy ? "生成中" : "提问"}
            </button>
          </div>
        </form>

        <article className="answer-box" aria-live="polite">
          <h3>回答</h3>
          <p>{answer?.answer ?? "尚未生成回答"}</p>
          {answer ? (
            <div className="feedback-row">
              <button type="button" onClick={() => void onFeedback("useful")}>
                有用
              </button>
              <button type="button" className="secondary" onClick={() => void onFeedback("citation_issue")}>
                引用有误
              </button>
            </div>
          ) : null}
        </article>
      </div>

      <aside className="panel source-panel">
        <div className="section-header compact">
          <h2>引用资料</h2>
          <span>{answer?.citations.length ?? 0}</span>
        </div>
        <div className="source-list">
          {answer?.citations.map((citation) => (
            <button className="source-card" key={`${citation.label}-${citation.document_title}`} onClick={onCitationClick} type="button">
              <div className="source-title">
                <strong>{citation.label}</strong>
                <span>{citation.document_title}</span>
              </div>
              <p>{citation.snippet}</p>
              <footer>
                <span>{citation.section_path ?? "No section"}</span>
                <span>{citation.page_no === null ? "No page" : `Page ${citation.page_no}`}</span>
              </footer>
            </button>
          )) ?? <p className="empty-text">暂无引用</p>}
        </div>
        {answer ? (
          <div className="trace-line">
            <span>Trace</span>
            <code>{answer.trace_id}</code>
          </div>
        ) : null}
      </aside>
    </section>
  );
}

function QuizPanel({
  detail,
  quizAttempt,
  quizAnswers,
  quizResult,
  busy,
  onBegin,
  onGenerate,
  onSubmit,
  onUpdateAnswer,
}: {
  detail: TrainingTaskDetail | null;
  quizAttempt: QuizAttempt | null;
  quizAnswers: Record<string, string[]>;
  quizResult: QuizSubmissionResult | null;
  busy: boolean;
  onBegin: () => void;
  onGenerate: () => void;
  onSubmit: () => void;
  onUpdateAnswer: (question: QuizQuestion, optionId: string) => void;
}) {
  const quiz = detail?.quiz;
  if (!quiz) {
    return (
      <section className="panel detail-panel">
        <div className="section-header">
          <div>
            <h2>测验</h2>
            <p>基于当前任务资料生成题目</p>
          </div>
          <button type="button" disabled={busy} onClick={onGenerate}>
            基于资料生成
          </button>
        </div>
        <p className="empty-text">暂无测验</p>
      </section>
    );
  }

  return (
    <section className="panel quiz-panel">
      <div className="section-header">
        <div>
          <h2>{quiz.quiz.title}</h2>
          <p>{quiz.quiz.passing_score}%</p>
        </div>
        <div className="button-row">
          <button type="button" className="secondary" disabled={busy} onClick={onGenerate}>
            基于资料生成
          </button>
          <button type="button" className="secondary" disabled={busy} onClick={onBegin}>
            领取测验
          </button>
          <button type="button" disabled={busy} onClick={onSubmit}>
            提交答案
          </button>
        </div>
      </div>

      <div className="quiz-state">
        <span>{quizAttempt?.status ?? "not_started"}</span>
        <strong>{quizResult ? `${Math.round(quizResult.attempt.score)}%` : "--"}</strong>
      </div>

      <div className="question-list">
        {quiz.questions.map((question) => {
          const result = quizResult?.answers.find((answer) => answer.question_id === question.id);
          return (
            <article className={result?.correct === false ? "question-card missed" : "question-card"} key={question.id}>
              <header>
                <span>{question.sort_order}</span>
                <h3>{question.prompt}</h3>
              </header>
              <div className="option-list">
                {question.options.map((option) => {
                  const selected = (quizAnswers[question.id] ?? []).includes(option.id);
                  return (
                    <button
                      className={selected ? "option selected" : "option"}
                      key={option.id}
                      type="button"
                      onClick={() => onUpdateAnswer(question, option.id)}
                    >
                      <strong>{option.id}</strong>
                      <span>{option.text}</span>
                    </button>
                  );
                })}
              </div>
              {result ? (
                <footer>
                  <span>{result.correct ? "正确" : "错误"}</span>
                  <p>{result.explanation}</p>
                </footer>
              ) : null}
            </article>
          );
        })}
      </div>

      {quizResult?.weak_points.length ? (
        <div className="weak-point-row">
          {quizResult.weak_points.map((point) => (
            <span key={point.weak_point}>{point.weak_point}</span>
          ))}
        </div>
      ) : null}
    </section>
  );
}

function RecordsPanel({ records }: { records: LearningRecord[] }) {
  return (
    <section className="panel table-panel">
      <div className="section-header">
        <h2>学习记录</h2>
        <span>{records.length}</span>
      </div>
      <div className="record-table">
        <div className="record-row header">
          <span>任务</span>
          <span>进度</span>
          <span>测验</span>
          <span>薄弱点</span>
        </div>
        {records.map((record) => (
          <div className="record-row" key={record.task_id}>
            <span>{record.task_title}</span>
            <span>{record.progress_percent}%</span>
            <span>{record.best_score === null ? "--" : `${Math.round(record.best_score)}%`}</span>
            <span>{record.weak_points.join(", ") || "--"}</span>
          </div>
        ))}
      </div>
    </section>
  );
}

function NotificationsPanel({ notifications }: { notifications: NotificationStatus[] }) {
  return (
    <section className="panel notification-panel">
      <div className="section-header">
        <h2>通知</h2>
        <span>{notifications.length}</span>
      </div>
      <div className="notification-list">
        {notifications.map((notification) => (
          <article key={notification.id}>
            <strong>{notification.task_title}</strong>
            <span>{notification.channel} · {notification.status}</span>
            <p>{notification.metadata.message ?? notification.channel}</p>
            {notification.metadata.delivery_id ? <p>{notification.metadata.delivery_id}</p> : null}
            <time>{formatDate(notification.sent_at ?? notification.scheduled_at)}</time>
          </article>
        ))}
        {notifications.length === 0 ? <p className="empty-text">暂无通知</p> : null}
      </div>
    </section>
  );
}

function EmptyPanel({ title }: { title: string }) {
  return (
    <section className="panel empty-panel">
      <h2>{title}</h2>
      <p>暂无数据</p>
    </section>
  );
}

function formatDate(value: string | null) {
  if (!value) {
    return "--";
  }
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return value;
  }
  return new Intl.DateTimeFormat("zh-CN", {
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  }).format(date);
}
