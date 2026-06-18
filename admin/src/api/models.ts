import { apiRequest } from "./client";
import type {
  ModelMockCallResponse,
  ModelProviderSummary,
  ModelRouteSummary
} from "../types/model";

export function listModelProviders() {
  return apiRequest<ModelProviderSummary[]>("/api/admin/models/providers");
}

export function listModelRoutes() {
  return apiRequest<ModelRouteSummary[]>("/api/admin/models/routes");
}

export function runModelMockCall() {
  return apiRequest<ModelMockCallResponse>("/api/admin/models/mock-call", {
    method: "POST"
  });
}
