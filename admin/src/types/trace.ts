export type RunSummary = {
  id: string;
  run_type: string;
  status: string;
  trace_id: string;
};

export type RunStepSummary = {
  id: string;
  run_id: string;
  parent_step_id: string | null;
  step_type: string;
  status: string;
};

export type RunEventSummary = {
  id: string;
  run_id: string;
  step_id: string | null;
  sequence_no: number;
  event_type: string;
};

export type RunGraph = {
  run: RunSummary;
  steps: RunStepSummary[];
  events: RunEventSummary[];
};

export type TraceBundleSummary = {
  id: string;
  tenant_id: string;
  run_id: string;
  trace_id: string;
  bundle_type: string;
  status: string;
  summary: Record<string, unknown>;
  captured_at: string;
  updated_at: string;
};

export type TraceBundleDetail = TraceBundleSummary & {
  graph: RunGraph | Record<string, unknown>;
  retention_policy: Record<string, unknown>;
  captured_by: string | null;
};

export type TraceReplaySummary = {
  id: string;
  tenant_id: string;
  trace_bundle_id: string;
  source_run_id: string;
  replay_run_id: string | null;
  status: string;
  config: Record<string, unknown>;
  result: Record<string, unknown>;
  requested_by: string | null;
  started_at: string | null;
  finished_at: string | null;
  created_at: string;
  updated_at: string;
};

export type EvalCaptureSummary = {
  id: string;
  tenant_id: string;
  trace_bundle_id: string;
  eval_dataset_id: string | null;
  eval_case_id: string | null;
  eval_run_id: string | null;
  capture_type: string;
  status: string;
  input: Record<string, unknown>;
  expected: Record<string, unknown>;
  metadata: Record<string, unknown>;
  created_by: string | null;
  applied_at: string | null;
  created_at: string;
  updated_at: string;
};

export type CreateTraceReplayRequest = {
  config?: Record<string, unknown>;
};

export type CreateEvalCaptureRequest = {
  eval_dataset_id?: string | null;
  eval_case_id?: string | null;
  eval_run_id?: string | null;
  capture_type?: string;
  expected?: Record<string, unknown>;
  metadata?: Record<string, unknown>;
};
