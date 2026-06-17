export type EvalDataset = {
  id: string;
  code: string;
  name: string;
  description: string | null;
  case_count: number;
  run_count: number;
  latest_run_status: string | null;
  created_at: string;
  updated_at: string;
};

export type EvalCase = {
  id: string;
  eval_dataset_id: string;
  case_type: string;
  input: Record<string, unknown>;
  expected: Record<string, unknown>;
  metadata: Record<string, unknown>;
  review_status: string;
  reviewed_by: string | null;
  reviewed_at: string | null;
  review_note: string | null;
  created_at: string;
};

export type EvalRun = {
  id: string;
  eval_dataset_id: string;
  dataset_code: string;
  status: string;
  summary: Record<string, unknown>;
  created_by: string | null;
  result_count: number;
  passed_count: number;
  failed_count: number;
  created_at: string;
  finished_at: string | null;
};

export type EvalResult = {
  id: string;
  eval_run_id: string;
  eval_case_id: string;
  case_type: string;
  status: string;
  metrics: Record<string, unknown>;
  output: Record<string, unknown>;
  error_message: string | null;
  created_at: string;
};

export type EvalRunDetail = {
  run: EvalRun;
  results: EvalResult[];
};

export type EvalTrend = {
  bucket_date: string;
  run_count: number;
  average_score: number | null;
  passed_count: number;
  failed_count: number;
};

export type CreateEvalDatasetRequest = {
  code: string;
  name: string;
  description: string;
};

export type CreateEvalCaseRequest = {
  case_type: string;
  input: Record<string, unknown>;
  expected: Record<string, unknown>;
  metadata: Record<string, unknown>;
};

export type RunEvalRequest = {
  eval_dataset_id: string;
  config: Record<string, unknown>;
};

export type CreateEvalCaseFromFeedbackRequest = {
  feedback_id: string;
  metadata: Record<string, unknown>;
};

export type ReviewEvalCaseRequest = {
  review_status: "approved" | "rejected";
  review_note: string;
};
