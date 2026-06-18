import { apiRequest } from "./client";
import type {
  CreateEvalCaseFromFeedbackRequest,
  CreateEvalCaseRequest,
  CreateEvalDatasetRequest,
  EvalCase,
  EvalDataset,
  EvalRun,
  EvalRunDetail,
  EvalTrend,
  ReviewEvalCaseRequest,
  RunEvalRequest
} from "../types/eval";

export function listEvalDatasets() {
  return apiRequest<EvalDataset[]>("/api/admin/evals/datasets");
}

export function createEvalDataset(request: CreateEvalDatasetRequest) {
  return apiRequest<EvalDataset>("/api/admin/evals/datasets", {
    method: "POST",
    body: JSON.stringify(request)
  });
}

export function listEvalCases(datasetId: string) {
  return apiRequest<EvalCase[]>(`/api/admin/evals/datasets/${datasetId}/cases`);
}

export function createEvalCase(datasetId: string, request: CreateEvalCaseRequest) {
  return apiRequest<EvalCase>(`/api/admin/evals/datasets/${datasetId}/cases`, {
    method: "POST",
    body: JSON.stringify(request)
  });
}

export function createEvalCaseFromFeedback(
  datasetId: string,
  request: CreateEvalCaseFromFeedbackRequest
) {
  return apiRequest<EvalCase>(`/api/admin/evals/datasets/${datasetId}/cases/from-feedback`, {
    method: "POST",
    body: JSON.stringify(request)
  });
}

export function reviewEvalCase(caseId: string, request: ReviewEvalCaseRequest) {
  return apiRequest<EvalCase>(`/api/admin/evals/cases/${caseId}/review`, {
    method: "POST",
    body: JSON.stringify(request)
  });
}

export function listEvalRuns() {
  return apiRequest<EvalRun[]>("/api/admin/evals/runs");
}

export function runEval(request: RunEvalRequest) {
  return apiRequest<EvalRunDetail>("/api/admin/evals/runs", {
    method: "POST",
    body: JSON.stringify(request)
  });
}

export function getEvalRun(runId: string) {
  return apiRequest<EvalRunDetail>(`/api/admin/evals/runs/${runId}`);
}

export function listEvalTrends(datasetId?: string) {
  const suffix = datasetId ? `?dataset_id=${encodeURIComponent(datasetId)}` : "";
  return apiRequest<EvalTrend[]>(`/api/admin/evals/trends${suffix}`);
}

export function exportEvalRun(runId: string) {
  return apiRequest<Record<string, unknown>>(`/api/admin/evals/runs/${runId}/export?format=json`);
}
