export type ModelProviderSummary = {
  id: string;
  provider_type: string;
  name: string;
  enabled: boolean;
};

export type ModelRouteSummary = {
  id: string;
  task: string;
  model_kind: string;
  model_profile: string;
  priority: number;
};

export type TenantContext = {
  tenant_id: string;
  user_id: string;
  roles: string[];
};

export type ModelProfileRef = {
  provider_type: string;
  deployment_id: string;
  model_profile_id: string;
  model_name: string;
};

export type ModelMessage = {
  role: string;
  content: string;
};

export type ModelInput =
  | { Messages: ModelMessage[] }
  | { Embeddings: { texts: string[] } }
  | { Rerank: { query: string; documents: string[] } }
  | { AudioRef: { uri: string } }
  | { Text: { text: string } };

export type ModelRequest = {
  tenant: TenantContext;
  task: string;
  kind: string;
  capabilities: string[];
  input: ModelInput;
};

export type ModelOutput =
  | { Text: { text: string } }
  | { Embeddings: { vectors: number[][] } }
  | { Rerank: { scores: number[] } }
  | { AudioRef: { uri: string } }
  | "Empty";

export type ModelUsage = {
  input_units: number;
  output_units: number;
  estimated_cost: number | null;
};

export type ModelResponse = {
  profile: ModelProfileRef;
  status: string;
  output: ModelOutput;
  usage: ModelUsage;
  latency_ms: number | null;
};

export type UsageWriteSummary = {
  id: string;
  metric: string;
  amount: number;
};

export type QuotaCheck = {
  policy_id: string;
  metric: string;
  period: string;
  limit_value: number;
  used: number;
  remaining: number;
  allowed: boolean;
};

export type RateLimitCheck = {
  policy_id: string;
  key_template: string;
  limit_value: number;
  window_seconds: number;
  used_in_window: number;
  remaining: number;
  allowed: boolean;
};

export type UsageSmokeResult = {
  dimensions: string[];
  written: UsageWriteSummary[];
  quota: QuotaCheck;
  rate_limit: RateLimitCheck;
};

export type ModelMockCallResponse = {
  request: ModelRequest;
  response: ModelResponse;
  model_usage_id: string;
  usage_hook: UsageSmokeResult;
};
