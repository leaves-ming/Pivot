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

export type AgentTraceEvent = {
  id: string;
  sequence_no: number;
  event_type: string;
  step_id: string | null;
  payload: Record<string, unknown>;
  created_at: string;
};

export type AgentRunSummary = {
  id: string;
  run_id: string;
  status: string;
  intent: string;
  input: Record<string, unknown>;
  output: Record<string, unknown>;
  final_answer: string | null;
  pending_action: Record<string, unknown>;
  created_at: string;
  updated_at: string;
  finished_at: string | null;
};

export type AgentRunDetail = {
  run: AgentRunSummary;
  trace: AgentTraceEvent[];
};

export type ApprovalRequest = {
  run_id: string;
  step_id: string;
  tool_code: string;
  tool_input: Record<string, unknown>;
  risk_level: string;
  resume_token: string;
};

export type CreateAgentRunRequest = {
  agent_id: string;
  intent?: string;
  input: string;
  tool_code: string | null;
  tool_input: Record<string, unknown> | null;
};

export type CreateAgentRunResponse = {
  detail: AgentRunDetail;
  approval_request: ApprovalRequest | null;
};

export type ResumeAgentRunResponse = {
  detail: AgentRunDetail;
};

export type CancelAgentRunResponse = {
  detail: AgentRunDetail;
};

export type ResumeAgentRunRequest = {
  approved: boolean;
  resume_token: string;
  note: string;
};

export function listAgentRuns() {
  return apiRequest<AgentRunSummary[]>("/api/agent/runs");
}

export function getAgentRun(agentRunId: string) {
  return apiRequest<AgentRunDetail>(`/api/agent/runs/${agentRunId}`);
}

export function createAgentRun(request: CreateAgentRunRequest) {
  return apiRequest<CreateAgentRunResponse>("/api/agent/runs", {
    method: "POST",
    body: JSON.stringify(request),
  });
}

export function resumeAgentRun(agentRunId: string, request: ResumeAgentRunRequest) {
  return apiRequest<ResumeAgentRunResponse>(`/api/admin/agents/runs/${agentRunId}/resume`, {
    method: "POST",
    body: JSON.stringify(request),
  });
}

export function cancelAgentRun(agentRunId: string) {
  return apiRequest<CancelAgentRunResponse>(`/api/admin/agents/runs/${agentRunId}/cancel`, {
    method: "POST",
  });
}

export function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : "Request failed";
}

async function apiRequest<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_URL}${path}`, {
    ...init,
    headers: {
      "content-type": "application/json",
      "x-pivot-tenant-id": TENANT_ID,
      "x-pivot-user-id": USER_ID,
      "x-pivot-role-codes": "customer_admin",
      ...(init?.headers ?? {}),
    },
    cache: "no-store",
  });
  const body = (await response.json().catch(() => ({}))) as ApiEnvelope<T> & ApiErrorEnvelope;

  if (!response.ok) {
    throw new Error(body.error?.message ?? `Request failed: ${response.status}`);
  }

  return body.data;
}
