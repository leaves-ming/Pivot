export type ToolSummary = {
  id: string;
  code: string;
  name: string;
  description: string | null;
  tool_type: string;
  input_schema: Record<string, unknown>;
  output_schema: Record<string, unknown>;
  permission_code: string;
  risk_level: string;
  approval_policy: Record<string, unknown>;
  timeout_seconds: number;
  metadata: Record<string, unknown>;
  enabled: boolean;
  created_at: string;
  updated_at: string;
};

export type ToolCall = {
  id: string;
  tool_id: string;
  tool_code: string;
  tool_name: string;
  status: string;
  input: Record<string, unknown>;
  output: Record<string, unknown>;
  risk_result: Record<string, unknown>;
  approved_by: string | null;
  cost: string | null;
  latency_ms: number | null;
  error_message: string | null;
  metadata: Record<string, unknown>;
  created_at: string;
  finished_at: string | null;
};

export type SaveToolRequest = {
  code: string;
  name: string;
  description: string;
  tool_type: string;
  input_schema: Record<string, unknown>;
  output_schema: Record<string, unknown>;
  permission_code: string;
  risk_level: string;
  approval_policy: Record<string, unknown>;
  timeout_seconds: number;
  metadata: Record<string, unknown>;
  enabled: boolean;
};

export type EnableToolRequest = {
  enabled: boolean;
};

export type ExecuteToolRequest = {
  input: Record<string, unknown>;
  approved_by: string | null;
  metadata: Record<string, unknown>;
};

export type ExecuteToolResponse = {
  tool_call: ToolCall;
  output: Record<string, unknown>;
  approval_required: boolean;
};
