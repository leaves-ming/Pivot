const apiUrl =
  process.env.NEXT_PUBLIC_API_BASE_URL ??
  process.env.NEXT_PUBLIC_PIVOT_BACKEND_URL ??
  process.env.NEXT_PUBLIC_PIVOT_API_URL ??
  "http://127.0.0.1:8080";
const tenantId = "00000000-0000-0000-0000-000000000101";
const userId = "00000000-0000-0000-0000-000000009002";
const roleCodes = "employee";

type ApiEnvelope<T> = {
  data: T;
};

type ApiErrorEnvelope = {
  error?: {
    code: string;
    message: string;
  };
};

export type AppSummary = {
  id: string;
  code: string;
  name: string;
  app_type: string;
  brand_config: {
    name?: string;
    logo_text?: string;
    primary_color?: string;
    accent_color?: string;
  };
  default_config: Record<string, unknown>;
  published_version: string | null;
};

export type LearningProgress = {
  status: string;
  progress_percent: number;
  qa_count: number;
  citation_click_count: number;
  quiz_attempt_count: number;
  started_at: string | null;
  completed_at: string | null;
  last_activity_at: string | null;
};

export type TrainingTask = {
  id: string;
  title: string;
  description: string | null;
  status: string;
  due_at: string | null;
  material_count: number;
  quiz_count: number;
  progress: LearningProgress;
};

export type TrainingMaterial = {
  id: string;
  dataset_id: string;
  dataset_name: string;
  title: string | null;
  sort_order: number;
};

export type QuizOption = {
  id: string;
  text: string;
};

export type QuizQuestion = {
  id: string;
  question_type: "single_choice" | "multiple_choice" | "true_false";
  prompt: string;
  options: QuizOption[];
  citation_refs: Array<{ label?: string; dataset_id?: string }>;
  sort_order: number;
  points: number;
};

export type QuizSummary = {
  id: string;
  title: string;
  description: string | null;
  status: string;
  passing_score: number;
  max_attempts: number;
  question_count: number;
};

export type QuizAttempt = {
  id: string;
  task_id: string;
  quiz_id: string;
  status: string;
  score: number;
  max_score: number;
  passed: boolean;
  started_at: string;
  submitted_at: string | null;
};

export type QuizDetail = {
  quiz: QuizSummary;
  questions: QuizQuestion[];
  latest_attempt: QuizAttempt | null;
};

export type TrainingTaskDetail = {
  task: TrainingTask;
  materials: TrainingMaterial[];
  quiz: QuizDetail | null;
  notification: NotificationStatus | null;
};

export type NotificationStatus = {
  id: string;
  task_id: string;
  task_title: string;
  channel: string;
  status: string;
  scheduled_at: string | null;
  sent_at: string | null;
  read_at: string | null;
  metadata: {
    title?: string;
    message?: string;
    chat_id?: string;
    delivery_id?: string;
  };
};

export type LearningRecord = {
  task_id: string;
  task_title: string;
  due_at: string | null;
  status: string;
  progress_percent: number;
  qa_count: number;
  citation_click_count: number;
  quiz_attempt_count: number;
  best_score: number | null;
  passed: boolean;
  weak_points: string[];
  started_at: string | null;
  completed_at: string | null;
  last_activity_at: string | null;
};

export type Workspace = {
  app: AppSummary;
  tasks: TrainingTask[];
  records: LearningRecord[];
  notifications: NotificationStatus[];
  stats: {
    pending_tasks: number;
    pending_quizzes: number;
    completed_tasks: number;
    qa_count: number;
  };
};

export type Citation = {
  index: number;
  label: string;
  document_title: string;
  section_path: string | null;
  page_no: number | null;
  snippet: string;
  sources: string[];
};

export type RagAnswer = {
  answer: string;
  citations: Citation[];
  conversation_id: string;
  rag_run_id: string;
  trace_id: string;
  latency_ms: number;
  retrieval: {
    vector_status: string;
    returned_hit_count: number;
  };
};

export type TrainingAskResponse = {
  rag: RagAnswer;
  progress: LearningProgress;
};

export type QuizAnswerResult = {
  question_id: string;
  prompt: string;
  answer: string[];
  correct_answer: string[];
  correct: boolean;
  points_awarded: number;
  points: number;
  explanation: string | null;
  weak_point: string | null;
};

export type QuizSubmissionResult = {
  attempt: QuizAttempt;
  answers: QuizAnswerResult[];
  progress: LearningProgress;
  weak_points: Array<{ weak_point: string; wrong_count: number }>;
};

export type GenerateQuizResponse = {
  quiz_id: string;
  question_count: number;
  rag: {
    trace_id: string;
    citation_count: number;
  };
};

export type AskTrainingTaskRequest = {
  question: string;
  conversation_id: string | null;
  top_k: number;
  rerank: boolean;
};

export type RagFeedbackRequest = {
  feedback_type: "useful" | "citation_issue";
  useful: boolean;
  citation_labels: string[];
  comment: string;
  metadata: Record<string, unknown>;
};

export type GenerateQuizRequest = {
  topic: string;
  difficulty: "basic" | "intermediate" | "advanced";
  count: number;
  question_types: Array<QuizQuestion["question_type"]>;
};

export type SubmitQuizRequest = {
  answers: Array<{
    question_id: string;
    answer: string[];
  }>;
};

export function getTrainingWorkspace() {
  return apiRequest<Workspace>("/api/training/app");
}

export function getTrainingTask(taskId: string) {
  return apiRequest<TrainingTaskDetail>(`/api/training/tasks/${taskId}`);
}

export function startTrainingTask(taskId: string) {
  return apiRequest<LearningProgress>(`/api/training/tasks/${taskId}/start`, {
    method: "POST",
  });
}

export function askTrainingTask(taskId: string, request: AskTrainingTaskRequest) {
  return apiRequest<TrainingAskResponse>(`/api/training/tasks/${taskId}/ask`, {
    method: "POST",
    body: JSON.stringify(request),
  });
}

export function sendTrainingRagFeedback(taskId: string, ragRunId: string, request: RagFeedbackRequest) {
  return apiRequest<void>(`/api/training/tasks/${taskId}/rag-runs/${ragRunId}/feedback`, {
    method: "POST",
    body: JSON.stringify(request),
  });
}

export function recordTrainingCitationClick(taskId: string) {
  return apiRequest<LearningProgress>(`/api/training/tasks/${taskId}/citations/click`, {
    method: "POST",
  });
}

export function createQuizAttempt(taskId: string) {
  return apiRequest<QuizAttempt>(`/api/training/tasks/${taskId}/quiz/attempts`, {
    method: "POST",
  });
}

export function generateTrainingQuiz(taskId: string, request: GenerateQuizRequest) {
  return apiRequest<GenerateQuizResponse>(`/api/training/tasks/${taskId}/quiz/generate`, {
    method: "POST",
    body: JSON.stringify(request),
  });
}

export function submitTrainingQuizAttempt(attemptId: string, request: SubmitQuizRequest) {
  return apiRequest<QuizSubmissionResult>(`/api/training/quiz-attempts/${attemptId}/submit`, {
    method: "POST",
    body: JSON.stringify(request),
  });
}

export function errorMessage(error: unknown) {
  return error instanceof Error ? error.message : "Request failed";
}

async function apiRequest<T>(path: string, init: RequestInit = {}) {
  const headers = new Headers(init.headers);
  if (!(init.body instanceof FormData)) {
    headers.set("content-type", "application/json");
  }
  headers.set("x-pivot-tenant-id", tenantId);
  headers.set("x-pivot-user-id", userId);
  headers.set("x-pivot-role-codes", roleCodes);

  const response = await fetch(`${apiUrl}${path}`, {
    ...init,
    headers,
  });
  const payload = (await response.json().catch(() => ({}))) as ApiEnvelope<T> & ApiErrorEnvelope;
  if (!response.ok) {
    throw new Error(payload.error?.message ?? "Request failed");
  }
  return payload.data;
}
