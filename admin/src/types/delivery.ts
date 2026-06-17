export type DeliveryTemplate = {
  id: string;
  code: string;
  name: string;
  version: string;
  category: string | null;
  role_count: number;
  app_count: number;
  smoke_check_count: number;
  manifest: Record<string, unknown>;
  created_at: string;
  updated_at: string;
};

export type TemplateValidation = {
  valid: boolean;
  errors: string[];
  warnings: string[];
  capabilities: Record<string, number>;
};

export type DeliveryApply = {
  id: string;
  template_id: string;
  template_code: string;
  tenant_id: string;
  mode: string;
  status: string;
  plan: Record<string, unknown>;
  result: Record<string, unknown>;
  manual_steps: unknown[];
  applied_by: string | null;
  created_at: string;
  finished_at: string | null;
};

export type DeliverySmokeRun = {
  id: string;
  template_id: string;
  template_code: string;
  tenant_id: string;
  apply_id: string | null;
  status: string;
  checks: Array<{ name: string; ok: boolean; detail: string }>;
  summary: Record<string, unknown>;
  created_by: string | null;
  created_at: string;
};

export type DeliveryApplyRequest = {
  create_tenant: boolean;
  target_tenant_code: string | null;
  target_tenant_name: string | null;
  overrides: {
    secrets: Array<{
      key: string;
      scope: string;
      configured: boolean;
      masked_value: string;
    }>;
    identity_providers: Array<{
      provider_type: string;
      name: string;
      allowed_domains: string[];
      tenant_policy: Record<string, unknown>;
    }>;
    knowledge_imports: Array<{
      dataset_code: string;
      dataset_name: string;
      title: string;
      source_uri: string;
    }>;
  };
};

export type DeliveryApplyResponse = {
  apply: DeliveryApply;
  validation: TemplateValidation;
  smoke: DeliverySmokeRun | null;
};

export type CreateDeliverySmokeRunRequest = {
  template_id: string;
  apply_id: string | null;
};
