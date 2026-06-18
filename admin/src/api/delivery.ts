import { apiRequest } from "./client";
import type {
  CreateDeliverySmokeRunRequest,
  DeliveryApply,
  DeliveryApplyRequest,
  DeliveryApplyResponse,
  DeliverySmokeRun,
  DeliveryTemplate,
  TemplateValidation
} from "../types/delivery";

export function listDeliveryTemplates() {
  return apiRequest<DeliveryTemplate[]>("/api/admin/delivery/templates");
}

export function listDeliveryApplies() {
  return apiRequest<DeliveryApply[]>("/api/admin/delivery/applies");
}

export function listDeliverySmokeRuns() {
  return apiRequest<DeliverySmokeRun[]>("/api/admin/delivery/smoke-runs");
}

export function validateDeliveryTemplate(templateId: string) {
  return apiRequest<TemplateValidation>(`/api/admin/delivery/templates/${templateId}/validate`);
}

export function runDeliveryAction(
  templateId: string,
  kind: "dry-run" | "apply",
  request: DeliveryApplyRequest
) {
  return apiRequest<DeliveryApplyResponse>(`/api/admin/delivery/templates/${templateId}/${kind}`, {
    method: "POST",
    body: JSON.stringify(request)
  });
}

export function createDeliverySmokeRun(request: CreateDeliverySmokeRunRequest) {
  return apiRequest<DeliverySmokeRun>("/api/admin/delivery/smoke-runs", {
    method: "POST",
    body: JSON.stringify(request)
  });
}
