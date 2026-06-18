import { apiRequest } from "./client";
import type {
  CreateEvalCaptureRequest,
  CreateTraceReplayRequest,
  EvalCaptureSummary,
  RunGraph,
  TraceBundleDetail,
  TraceBundleSummary,
  TraceReplaySummary
} from "../types/trace";

export function createMockRunGraph() {
  return apiRequest<RunGraph>("/api/admin/runs/graph/mock", {
    method: "POST"
  });
}

export function getRunGraph(runId: string) {
  return apiRequest<RunGraph>(`/api/admin/runs/${runId}/graph`, {
    cache: "no-store"
  });
}

export function listTraceBundles() {
  return apiRequest<TraceBundleSummary[]>("/api/admin/runs/trace-bundles", {
    cache: "no-store"
  });
}

export function captureTraceBundle(runId: string) {
  return apiRequest<TraceBundleDetail>(`/api/admin/runs/${runId}/trace-bundle`, {
    method: "POST"
  });
}

export function getTraceBundle(bundleId: string) {
  return apiRequest<TraceBundleDetail>(`/api/admin/runs/trace-bundles/${bundleId}`, {
    cache: "no-store"
  });
}

export function createTraceReplay(bundleId: string, request: CreateTraceReplayRequest = {}) {
  return apiRequest<TraceReplaySummary>(`/api/admin/runs/trace-bundles/${bundleId}/replays`, {
    method: "POST",
    body: JSON.stringify(request)
  });
}

export function createEvalCapture(bundleId: string, request: CreateEvalCaptureRequest = {}) {
  return apiRequest<EvalCaptureSummary>(
    `/api/admin/runs/trace-bundles/${bundleId}/eval-captures`,
    {
      method: "POST",
      body: JSON.stringify(request)
    }
  );
}
