import { afterEach, describe, expect, test, vi } from "vitest";
import { getProductionConfigExport, getProductionReadiness } from "./production";
import { expectCall, stubApiResponse } from "./test-support";

describe("production api client", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  test("uses readiness and config export routes", async () => {
    const fetchMock = stubApiResponse({
      status: "ready",
      queue_runtime: {
        backend: "postgres",
        batch_size: 10,
        postgres_agent_worker_supported: true,
        rabbitmq_selected: false,
        rabbitmq_configured: false,
        rabbitmq_adapter_status: "not_selected"
      },
      agent_worker_runtime: {
        enabled: true,
        queue: "agent",
        backend: "postgres",
        batch_size: 10,
        lease_timeout_seconds: 300,
        status: "enabled"
      }
    });

    await getProductionReadiness();
    const config = await getProductionConfigExport();

    expectCall(fetchMock, 1, "/api/admin/production/readiness");
    expectCall(fetchMock, 2, "/api/admin/production/config-export");
    expect(config.queue_runtime.backend).toBe("postgres");
    expect(config.agent_worker_runtime.status).toBe("enabled");
  });
});
