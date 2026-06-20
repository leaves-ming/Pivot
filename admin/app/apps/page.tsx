"use client";

import { ClipboardList, Plus, RefreshCw, Rocket, Send } from "lucide-react";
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

type AppSummary = {
  id: string;
  code: string;
  name: string;
  app_type: string;
  status: string;
  visibility: string;
  entry_url: string | null;
  default_dataset_id: string | null;
  published_version: string | null;
  draft_version: string | null;
};

type Dataset = {
  id: string;
  name: string;
  status: string;
  visibility: string;
  document_count: number;
};

type LearningProgress = {
  status: string;
  progress_percent: number;
  qa_count: number;
  citation_click_count: number;
  quiz_attempt_count: number;
};

type TrainingTask = {
  id: string;
  app_id: string | null;
  title: string;
  description: string | null;
  status: string;
  due_at: string | null;
  material_count: number;
  quiz_count: number;
  progress: LearningProgress;
};

type TenantLearningRecord = {
  user_id: string;
  display_name: string;
  assigned_count: number;
  completed_count: number;
  average_progress: number;
  qa_count: number;
  quiz_attempt_count: number;
  passed_quiz_count: number;
  weak_points: string[];
};

type TrainingTaskDetail = {
  task: TrainingTask;
};

export default function AppsPage() {
  const [apps, setApps] = useState<AppSummary[]>([]);
  const [datasets, setDatasets] = useState<Dataset[]>([]);
  const [tasks, setTasks] = useState<TrainingTask[]>([]);
  const [records, setRecords] = useState<TenantLearningRecord[]>([]);
  const [appName, setAppName] = useState("Customer Training App");
  const [appCode, setAppCode] = useState("customer-training");
  const [taskTitle, setTaskTitle] = useState("Policy Readiness Training");
  const [taskDescription, setTaskDescription] = useState("Complete the material review and pass the readiness quiz.");
  const [dueAt, setDueAt] = useState("");
  const [selectedAppId, setSelectedAppId] = useState("");
  const [selectedDatasetId, setSelectedDatasetId] = useState("");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const trainingApps = useMemo(() => apps.filter((app) => app.app_type === "training"), [apps]);
  const selectedDataset = useMemo(
    () => datasets.find((dataset) => dataset.id === selectedDatasetId),
    [datasets, selectedDatasetId]
  );

  useEffect(() => {
    void refreshAll();
  }, []);

  async function refreshAll() {
    setBusy(true);
    setError(null);
    try {
      const [nextApps, nextDatasets, nextTasks, nextRecords] = await Promise.all([
        apiRequest<AppSummary[]>("/api/admin/apps"),
        apiRequest<Dataset[]>("/api/admin/knowledge/datasets"),
        apiRequest<TrainingTask[]>("/api/admin/training/tasks"),
        apiRequest<TenantLearningRecord[]>("/api/admin/training/records")
      ]);
      setApps(nextApps);
      setDatasets(nextDatasets);
      setTasks(nextTasks);
      setRecords(nextRecords);
      setSelectedAppId((current) => current || nextApps.find((app) => app.app_type === "training")?.id || "");
      setSelectedDatasetId((current) => current || nextDatasets[0]?.id || "");
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setBusy(false);
    }
  }

  async function createApp(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setNotice(null);
    setError(null);
    try {
      const app = await apiRequest<AppSummary>("/api/admin/apps", {
        method: "POST",
        body: JSON.stringify({
          code: appCode,
          name: appName,
          app_type: "training",
          brand_config: {
            name: appName,
            logo_text: "TR",
            primary_color: "#20625d",
            accent_color: "#9a5b00"
          },
          default_config: {
            entry_url: "http://localhost:3002",
            default_dataset_id: selectedDatasetId
          },
          visibility: "tenant",
          default_dataset_id: selectedDatasetId,
          visible_role_codes: ["customer_admin", "training_manager", "employee"]
        })
      });
      setSelectedAppId(app.id);
      setNotice(`App created: ${app.name}`);
      await refreshAll();
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setBusy(false);
    }
  }

  async function publishApp(appId: string) {
    setBusy(true);
    setNotice(null);
    setError(null);
    try {
      await apiRequest(`/api/admin/apps/${appId}/publish`, {
        method: "POST",
        body: JSON.stringify({ version: "0.2.0" })
      });
      setNotice("App published");
      await refreshAll();
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setBusy(false);
    }
  }

  async function createTask(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedAppId || !selectedDatasetId) {
      setError("App and dataset are required");
      return;
    }
    setBusy(true);
    setNotice(null);
    setError(null);
    try {
      const task = await apiRequest<TrainingTaskDetail>("/api/admin/training/tasks", {
        method: "POST",
        body: JSON.stringify({
          app_id: selectedAppId,
          title: taskTitle,
          description: taskDescription,
          due_at: dueAt || null,
          dataset_ids: [selectedDatasetId],
          visible_role_codes: ["customer_admin", "training_manager", "employee"],
          publish: true,
          quiz: buildQuizPayload(taskTitle, selectedDataset?.name ?? "training material")
        })
      });
      setNotice(`Task created: ${task.task.title}`);
      await refreshAll();
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setBusy(false);
    }
  }

  async function publishTask(taskId: string) {
    setBusy(true);
    setNotice(null);
    setError(null);
    try {
      await apiRequest(`/api/admin/training/tasks/${taskId}/publish`, {
        method: "POST"
      });
      setNotice("Task published");
      await refreshAll();
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setBusy(false);
    }
  }

  return (
    <AdminShell eyebrow="M2 Training App" title="Apps">
      <section className="metric-grid overview-metrics" aria-label="App metrics">
        <div className="metric-card neutral">
          <span>Training apps</span>
          <strong>{trainingApps.length}</strong>
        </div>
        <div className="metric-card good">
          <span>Published tasks</span>
          <strong>{tasks.filter((task) => task.status === "published").length}</strong>
        </div>
        <div className="metric-card neutral">
          <span>Records</span>
          <strong>{records.length}</strong>
        </div>
        <div className="metric-card warn">
          <span>Datasets</span>
          <strong>{datasets.length}</strong>
        </div>
      </section>

      {notice ? <div className="notice wide">{notice}</div> : null}
      {error ? <div className="notice error wide">{error}</div> : null}

      <section className="split-grid app-admin-grid">
        <form className="knowledge-form" onSubmit={createApp}>
          <div className="form-heading">
            <Rocket size={18} aria-hidden="true" />
            <h2>Training App</h2>
          </div>
          <label className="field">
            Name
            <input value={appName} onChange={(event) => setAppName(event.target.value)} />
          </label>
          <label className="field">
            Code
            <input value={appCode} onChange={(event) => setAppCode(event.target.value)} />
          </label>
          <label className="field">
            Default dataset
            <select value={selectedDatasetId} onChange={(event) => setSelectedDatasetId(event.target.value)}>
              {datasets.map((dataset) => (
                <option key={dataset.id} value={dataset.id}>
                  {dataset.name}
                </option>
              ))}
            </select>
          </label>
          <button className="secondary-action" type="submit" disabled={busy}>
            <Plus size={16} aria-hidden="true" />
            Create app
          </button>
        </form>

        <form className="knowledge-form" onSubmit={createTask}>
          <div className="form-heading">
            <ClipboardList size={18} aria-hidden="true" />
            <h2>Training Task</h2>
          </div>
          <label className="field">
            App
            <select value={selectedAppId} onChange={(event) => setSelectedAppId(event.target.value)}>
              {trainingApps.map((app) => (
                <option key={app.id} value={app.id}>
                  {app.name}
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            Title
            <input value={taskTitle} onChange={(event) => setTaskTitle(event.target.value)} />
          </label>
          <label className="field">
            Description
            <textarea value={taskDescription} onChange={(event) => setTaskDescription(event.target.value)} rows={3} />
          </label>
          <label className="field">
            Due at
            <input type="datetime-local" value={dueAt} onChange={(event) => setDueAt(event.target.value)} />
          </label>
          <button className="secondary-action" type="submit" disabled={busy}>
            <Send size={16} aria-hidden="true" />
            Publish task
          </button>
        </form>
      </section>

      <section className="panel table-panel wide app-table">
        <div className="table-header">
          <h2>Apps</h2>
          <button className="secondary-action" type="button" onClick={() => void refreshAll()} disabled={busy}>
            <RefreshCw size={16} aria-hidden="true" />
            Refresh
          </button>
        </div>
        <div className="data-table">
          <div className="data-row header">
            <span>Name</span>
            <span>Status</span>
            <span>Release</span>
            <span>Entry</span>
            <span>Action</span>
          </div>
          {apps.map((app) => (
            <div className="data-row" key={app.id}>
              <span>{app.name}</span>
              <span className={`status-chip ${app.status}`}>{app.status}</span>
              <span>{app.published_version ?? app.draft_version ?? "--"}</span>
              <span>{app.entry_url ?? "--"}</span>
              <span>
                <button className="link-button" type="button" onClick={() => void publishApp(app.id)}>
                  Publish
                </button>
              </span>
            </div>
          ))}
        </div>
      </section>

      <section className="panel table-panel wide task-admin-table">
        <div className="table-header">
          <h2>Training Tasks</h2>
          <span>{tasks.length}</span>
        </div>
        <div className="data-table">
          <div className="data-row header">
            <span>Title</span>
            <span>Status</span>
            <span>Material</span>
            <span>Quiz</span>
            <span>Action</span>
          </div>
          {tasks.map((task) => (
            <div className="data-row" key={task.id}>
              <span>{task.title}</span>
              <span className={`status-chip ${task.status}`}>{task.status}</span>
              <span>{task.material_count}</span>
              <span>{task.quiz_count}</span>
              <span>
                <button className="link-button" type="button" onClick={() => void publishTask(task.id)}>
                  Publish
                </button>
              </span>
            </div>
          ))}
        </div>
      </section>

      <section className="panel table-panel wide record-admin-table">
        <div className="table-header">
          <h2>Learning Records</h2>
          <span>{records.length}</span>
        </div>
        <div className="data-table">
          <div className="data-row header">
            <span>User</span>
            <span>Progress</span>
            <span>Completed</span>
            <span>Quiz</span>
            <span>Weak points</span>
          </div>
          {records.map((record) => (
            <div className="data-row" key={record.user_id}>
              <span>{record.display_name}</span>
              <span>{record.average_progress}%</span>
              <span>{record.completed_count}/{record.assigned_count}</span>
              <span>{record.passed_quiz_count}/{record.quiz_attempt_count}</span>
              <span>{record.weak_points.join(", ") || "--"}</span>
            </div>
          ))}
        </div>
      </section>
    </AdminShell>
  );
}

function buildQuizPayload(title: string, datasetName: string) {
  return {
    title: `${title} Quiz`,
    description: "Readiness check",
    passing_score: 66,
    max_attempts: 3,
    questions: [
      {
        question_type: "single_choice",
        prompt: "Which action is required before planned leave?",
        options: [
          { id: "a", text: "Tell a teammate only" },
          { id: "b", text: "Submit the leave request for manager approval" },
          { id: "c", text: "Skip the HR workflow" }
        ],
        correct_answer: ["b"],
        explanation: "Planned leave must go through manager approval.",
        citation_refs: [{ label: datasetName }],
        weak_point: "leave policy",
        points: 1
      },
      {
        question_type: "multiple_choice",
        prompt: "Which items belong in a reimbursement request?",
        options: [
          { id: "a", text: "Receipts" },
          { id: "b", text: "Business purpose" },
          { id: "c", text: "Unrelated personal notes" }
        ],
        correct_answer: ["a", "b"],
        explanation: "Receipts and business context are required.",
        citation_refs: [{ label: datasetName }],
        weak_point: "finance policy",
        points: 1
      },
      {
        question_type: "true_false",
        prompt: "Passwords should be rotated every ninety days.",
        options: [
          { id: "true", text: "True" },
          { id: "false", text: "False" }
        ],
        correct_answer: ["true"],
        explanation: "Security training uses the ninety-day rotation cadence.",
        citation_refs: [{ label: datasetName }],
        weak_point: "security policy",
        points: 1
      }
    ]
  };
}

async function apiRequest<T>(path: string, init: RequestInit = {}) {
  const headers = new Headers(init.headers);
  headers.set("content-type", "application/json");
  headers.set("x-pivot-tenant-id", TENANT_ID);
  headers.set("x-pivot-user-id", USER_ID);

  const response = await fetch(`${API_URL}${path}`, {
    ...init,
    headers
  });
  const payload = (await response.json()) as ApiEnvelope<T> & ApiErrorEnvelope;
  if (!response.ok) {
    throw new Error(payload.error?.message ?? "Request failed");
  }
  return payload.data;
}

function errorMessage(error: unknown) {
  return error instanceof Error ? error.message : "Request failed";
}
