import { afterEach, describe, test, vi } from "vitest";
import { listModelProviders, listModelRoutes, runModelMockCall } from "./models";
import { expectCall, stubApiResponse } from "./test-support";

describe("models api client", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  test("uses model admin routes", async () => {
    const fetchMock = stubApiResponse([]);

    await listModelProviders();
    await listModelRoutes();
    await runModelMockCall();

    expectCall(fetchMock, 1, "/api/admin/models/providers");
    expectCall(fetchMock, 2, "/api/admin/models/routes");
    expectCall(fetchMock, 3, "/api/admin/models/mock-call", { method: "POST" });
  });
});
