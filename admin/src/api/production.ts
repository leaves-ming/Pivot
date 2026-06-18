import { apiRequest } from "./client";
import type { ProductionConfigExport, ProductionReadinessReport } from "../types/production";

export function getProductionReadiness() {
  return apiRequest<ProductionReadinessReport>("/api/admin/production/readiness");
}

export function getProductionConfigExport() {
  return apiRequest<ProductionConfigExport>("/api/admin/production/config-export");
}
