import { afterEach, describe, expect, test, vi } from "vitest";
import {
  cancelProviderCallLease,
  expireStaleProviderCallLeases,
  getAgentRun,
  listAgentRuns,
  listProviderCallLeases
} from "./agents";
import { expectCall, stubApiResponse } from "./test-support";

describe("agents api client", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  test("uses admin agent runtime routes", async () => {
    const fetchMock = stubApiResponse([]);

    await listAgentRuns();
    await getAgentRun("agent-run-1");
    await listProviderCallLeases();
    await expireStaleProviderCallLeases();
    await cancelProviderCallLease("lease-1");

    expectCall(fetchMock, 1, "/api/admin/agents/runs", { cache: "no-store" });
    expectCall(fetchMock, 2, "/api/admin/agents/runs/agent-run-1", { cache: "no-store" });
    expectCall(fetchMock, 3, "/api/admin/agents/provider-call-leases", { cache: "no-store" });
    expectCall(fetchMock, 4, "/api/admin/agents/provider-call-leases/expire-stale", {
      method: "POST"
    });
    expectCall(fetchMock, 5, "/api/admin/agents/provider-call-leases/lease-1/cancel", {
      method: "POST"
    });
  });

  test("returns the response data envelope", async () => {
    stubApiResponse([{ id: "run-1" }]);

    await expect(listAgentRuns()).resolves.toEqual([{ id: "run-1" }]);
  });
});
