"use client";

import { FileJson, Play, Plus, RefreshCw, Rocket, ToggleLeft } from "lucide-react";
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

type SkillSummary = {
  id: string;
  code: string;
  name: string;
  description: string | null;
  enabled: boolean;
  tenant_enabled: boolean;
  latest_version: string | null;
  published_version: string | null;
  updated_at: string;
};

type SkillVersion = {
  id: string;
  skill_id: string;
  version: string;
  manifest: Record<string, unknown>;
  status: string;
  published_at: string | null;
  eval_case_count: number;
  created_at: string;
};

type SkillRun = {
  id: string;
  skill_code: string;
  skill_version: string | null;
  task_id: string | null;
  run_id: string | null;
  status: string;
  latency_ms: number | null;
  output: {
    quiz_id?: string;
    question_count?: number;
    trace_id?: string;
  };
  created_at: string;
};

type TrainingTask = {
  id: string;
  title: string;
  status: string;
};

type GenerateResponse = {
  skill_run: SkillRun;
  quiz_id: string;
  question_count: number;
  rag: {
    trace_id: string;
    citation_count: number;
  };
};

const defaultManifest = {
  schema_version: "skill.v1",
  id: "training_quiz_generation",
  name: "Training Quiz Generation",
  input_schema: {
    type: "object",
    required: ["task_id", "topic", "count"],
    properties: {
      task_id: { type: "string" },
      topic: { type: "string" },
      difficulty: { type: "string", enum: ["basic", "intermediate", "advanced"] },
      count: { type: "integer", minimum: 1, maximum: 10 },
      question_types: {
        type: "array",
        items: { type: "string", enum: ["single_choice", "multiple_choice", "true_false"] }
      }
    }
  },
  output_schema: {
    type: "object",
    required: ["quiz_id", "questions"],
    properties: {
      quiz_id: { type: "string" },
      questions: { type: "array" },
      citations: { type: "array" }
    }
  },
  required_tools: ["knowledge_retrieval"],
  required_model_routes: ["rag.answer", "rag.embedding", "rag.rerank"],
  prompt_version: "training-quiz-generation-v1"
};

export default function SkillsPage() {
  const [skills, setSkills] = useState<SkillSummary[]>([]);
  const [versions, setVersions] = useState<SkillVersion[]>([]);
  const [runs, setRuns] = useState<SkillRun[]>([]);
  const [tasks, setTasks] = useState<TrainingTask[]>([]);
  const [selectedSkillId, setSelectedSkillId] = useState("");
  const [selectedTaskId, setSelectedTaskId] = useState("");
  const [versionName, setVersionName] = useState("0.2.0");
  const [manifestText, setManifestText] = useState(JSON.stringify(defaultManifest, null, 2));
  const [topic, setTopic] = useState("password rotation training");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const selectedSkill = useMemo(
    () => skills.find((skill) => skill.id === selectedSkillId) ?? null,
    [selectedSkillId, skills]
  );

  useEffect(() => {
    void refreshAll();
  }, []);

  useEffect(() => {
    if (selectedSkillId) {
      void refreshVersions(selectedSkillId);
    }
  }, [selectedSkillId]);

  async function refreshAll() {
    setBusy(true);
    setError(null);
    try {
      const [nextSkills, nextRuns, nextTasks] = await Promise.all([
        apiRequest<SkillSummary[]>("/api/admin/skills"),
        apiRequest<SkillRun[]>("/api/admin/skills/runs"),
        apiRequest<TrainingTask[]>("/api/admin/training/tasks")
      ]);
      setSkills(nextSkills);
      setRuns(nextRuns);
      setTasks(nextTasks);
      const quizSkill = nextSkills.find((skill) => skill.code === "training_quiz_generation");
      setSelectedSkillId((current) => current || quizSkill?.id || nextSkills[0]?.id || "");
      setSelectedTaskId((current) => current || nextTasks[0]?.id || "");
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setBusy(false);
    }
  }

  async function refreshVersions(skillId = selectedSkillId) {
    if (!skillId) {
      return;
    }
    setError(null);
    try {
      const nextVersions = await apiRequest<SkillVersion[]>(`/api/admin/skills/${skillId}/versions`);
      setVersions(nextVersions);
      const latest = nextVersions[0];
      if (latest) {
        setManifestText(JSON.stringify(latest.manifest, null, 2));
      }
    } catch (requestError) {
      setError(errorMessage(requestError));
    }
  }

  async function createVersion(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedSkillId) {
      return;
    }
    setBusy(true);
    setNotice(null);
    setError(null);
    try {
      const manifest = JSON.parse(manifestText) as Record<string, unknown>;
      const version = await apiRequest<SkillVersion>(`/api/admin/skills/${selectedSkillId}/versions`, {
        method: "POST",
        body: JSON.stringify({
          version: versionName,
          manifest,
          publish: true
        })
      });
      setNotice(`Version published: ${version.version}`);
      await refreshAll();
      await refreshVersions(selectedSkillId);
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setBusy(false);
    }
  }

  async function enableSkill(skill: SkillSummary) {
    setBusy(true);
    setNotice(null);
    setError(null);
    try {
      await apiRequest(`/api/admin/skills/${skill.id}/enable`, {
        method: "POST",
        body: JSON.stringify({
          enabled: !skill.tenant_enabled,
          config: {}
        })
      });
      setNotice(!skill.tenant_enabled ? "Skill enabled" : "Skill disabled");
      await refreshAll();
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setBusy(false);
    }
  }

  async function generateQuiz(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedTaskId) {
      return;
    }
    setBusy(true);
    setNotice(null);
    setError(null);
    try {
      const generated = await apiRequest<GenerateResponse>(
        `/api/admin/training/tasks/${selectedTaskId}/quiz/generate`,
        {
          method: "POST",
          body: JSON.stringify({
            topic,
            difficulty: "basic",
            count: 5,
            question_types: ["single_choice", "multiple_choice", "true_false"]
          })
        }
      );
      setNotice(
        `Generated ${generated.question_count} questions, trace ${generated.rag.trace_id}`
      );
      await refreshAll();
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setBusy(false);
    }
  }

  return (
    <AdminShell eyebrow="M3 Skill Manifest" title="Skills">
      <section className="metric-grid overview-metrics" aria-label="Skill metrics">
        <div className="metric-card neutral">
          <span>Skills</span>
          <strong>{skills.length}</strong>
        </div>
        <div className="metric-card good">
          <span>Enabled</span>
          <strong>{skills.filter((skill) => skill.tenant_enabled).length}</strong>
        </div>
        <div className="metric-card neutral">
          <span>Versions</span>
          <strong>{versions.length}</strong>
        </div>
        <div className="metric-card warn">
          <span>Runs</span>
          <strong>{runs.length}</strong>
        </div>
      </section>

      {notice ? <div className="notice wide">{notice}</div> : null}
      {error ? <div className="notice error wide">{error}</div> : null}

      <section className="panel table-panel wide skill-table">
        <div className="table-header">
          <h2>Skill Registry</h2>
          <span>{skills.length}</span>
        </div>
        <div className="data-table">
          <div className="data-row header">
            <span>Skill</span>
            <span>Version</span>
            <span>State</span>
            <span>Action</span>
          </div>
          {skills.map((skill) => (
            <div className="data-row" key={skill.id}>
              <span>
                <button className="link-button" onClick={() => setSelectedSkillId(skill.id)} type="button">
                  {skill.name}
                </button>
                <small>{skill.code}</small>
              </span>
              <span>{skill.published_version ?? skill.latest_version ?? "none"}</span>
              <span className={`status-chip ${skill.tenant_enabled ? "active" : "draft"}`}>
                {skill.tenant_enabled ? "enabled" : "disabled"}
              </span>
              <span>
                <button className="icon-text-button" disabled={busy} onClick={() => enableSkill(skill)} type="button">
                  <ToggleLeft size={16} aria-hidden="true" />
                </button>
              </span>
            </div>
          ))}
        </div>
      </section>

      <section className="split-grid app-admin-grid">
        <form className="knowledge-form" onSubmit={createVersion}>
          <div className="form-heading">
            <FileJson size={18} aria-hidden="true" />
            <h2>Manifest Version</h2>
          </div>
          <label className="field">
            Skill
            <input disabled value={selectedSkill?.code ?? ""} />
          </label>
          <label className="field">
            Version
            <input value={versionName} onChange={(event) => setVersionName(event.target.value)} />
          </label>
          <label className="field">
            Manifest
            <textarea rows={14} value={manifestText} onChange={(event) => setManifestText(event.target.value)} />
          </label>
          <button className="secondary-action" type="submit" disabled={busy || !selectedSkillId}>
            <Rocket size={16} aria-hidden="true" />
            Publish version
          </button>
        </form>

        <form className="knowledge-form" onSubmit={generateQuiz}>
          <div className="form-heading">
            <Play size={18} aria-hidden="true" />
            <h2>Generate Quiz</h2>
          </div>
          <label className="field">
            Task
            <select value={selectedTaskId} onChange={(event) => setSelectedTaskId(event.target.value)}>
              {tasks.map((task) => (
                <option key={task.id} value={task.id}>
                  {task.title}
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            Topic
            <input value={topic} onChange={(event) => setTopic(event.target.value)} />
          </label>
          <button className="secondary-action" type="submit" disabled={busy || !selectedTaskId}>
            <Plus size={16} aria-hidden="true" />
            Generate 5 questions
          </button>
        </form>
      </section>

      <section className="panel table-panel wide skill-run-table">
        <div className="table-header">
          <h2>Skill Runs</h2>
          <span>{runs.length}</span>
        </div>
        <div className="data-table">
          <div className="data-row header">
            <span>Run</span>
            <span>Status</span>
            <span>Output</span>
            <span>Latency</span>
          </div>
          {runs.map((run) => (
            <div className="data-row" key={run.id}>
              <span>
                <strong>{run.skill_code}</strong>
                <small>{run.skill_version ?? "unversioned"}</small>
              </span>
              <span className={`status-chip ${run.status}`}>{run.status}</span>
              <span>
                quiz {run.output.quiz_id ?? "none"} / questions {run.output.question_count ?? 0}
              </span>
              <span>{run.latency_ms === null ? "--" : `${run.latency_ms} ms`}</span>
            </div>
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
