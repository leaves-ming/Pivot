import { afterEach, describe, test, vi } from "vitest";
import {
  createDeliverySmokeRun,
  listDeliveryApplies,
  listDeliverySmokeRuns,
  listDeliveryTemplates,
  runDeliveryAction,
  validateDeliveryTemplate
} from "./delivery";
import { expectCall, stubApiResponse } from "./test-support";

describe("delivery api client", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  test("uses template, apply, and smoke routes", async () => {
    const fetchMock = stubApiResponse([]);
    const applyRequest = {
      create_tenant: false,
      target_tenant_code: null,
      target_tenant_name: null,
      overrides: { secrets: [], identity_providers: [], knowledge_imports: [] }
    };

    await listDeliveryTemplates();
    await listDeliveryApplies();
    await listDeliverySmokeRuns();
    await validateDeliveryTemplate("template-1");
    await runDeliveryAction("template-1", "apply", applyRequest);
    await createDeliverySmokeRun({ template_id: "template-1", apply_id: null });

    expectCall(fetchMock, 1, "/api/admin/delivery/templates");
    expectCall(fetchMock, 2, "/api/admin/delivery/applies");
    expectCall(fetchMock, 3, "/api/admin/delivery/smoke-runs");
    expectCall(fetchMock, 4, "/api/admin/delivery/templates/template-1/validate");
    expectCall(fetchMock, 5, "/api/admin/delivery/templates/template-1/apply", {
      method: "POST"
    });
    expectCall(fetchMock, 6, "/api/admin/delivery/smoke-runs", { method: "POST" });
  });
});
