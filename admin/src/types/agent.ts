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

export type AgentTraceEvent = {
  id: string;
  sequence_no: number;
  event_type: string;
  step_id: string | null;
  payload: Record<string, unknown>;
  created_at: string;
};

export type AgentRunDetail = {
  run: AgentRunSummary;
  trace: AgentTraceEvent[];
};

export type ProviderCallLeaseSummary = {
  id: string;
  tenant_id: string;
  run_id: string;
  agent_run_id: string | null;
  step_id: string | null;
  model_profile_id: string | null;
  provider_type: string;
  provider_request_id: string | null;
  lease_owner: string;
  status: string;
  heartbeat_at: string;
  expires_at: string;
  cancel_requested_at: string | null;
  completed_at: string | null;
  error_message: string | null;
  metadata: Record<string, unknown>;
  created_at: string;
  updated_at: string;
};

export type ExpireProviderCallLeasesResponse = {
  expired_count: number;
};

export type CancelProviderCallLeaseResponse = {
  lease: ProviderCallLeaseSummary;
};
