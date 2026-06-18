import { apiRequest } from "./client";
import type {
  AgentRunDetail,
  AgentRunSummary,
  CancelProviderCallLeaseResponse,
  ExpireProviderCallLeasesResponse,
  ProviderCallLeaseSummary
} from "../types/agent";

export function listAgentRuns() {
  return apiRequest<AgentRunSummary[]>("/api/admin/agents/runs", {
    cache: "no-store"
  });
}

export function getAgentRun(agentRunId: string) {
  return apiRequest<AgentRunDetail>(`/api/admin/agents/runs/${agentRunId}`, {
    cache: "no-store"
  });
}

export function listProviderCallLeases() {
  return apiRequest<ProviderCallLeaseSummary[]>("/api/admin/agents/provider-call-leases", {
    cache: "no-store"
  });
}

export function expireStaleProviderCallLeases() {
  return apiRequest<ExpireProviderCallLeasesResponse>("/api/admin/agents/provider-call-leases/expire-stale", {
    method: "POST"
  });
}

export function cancelProviderCallLease(leaseId: string) {
  return apiRequest<CancelProviderCallLeaseResponse>(`/api/admin/agents/provider-call-leases/${leaseId}/cancel`, {
    method: "POST"
  });
}
