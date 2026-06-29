import { afterEach, describe, test, vi } from "vitest";
import {
  captureTraceBundle,
  createEvalCapture,
  createMockRunGraph,
  createTraceReplay,
  getRunGraph,
  getTraceBundle,
  listTraceBundles
} from "./traces";
import { expectCall, stubApiResponse } from "./test-support";

describe("traces api client", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  test("uses run graph, trace bundle, replay, and eval capture routes", async () => {
    const fetchMock = stubApiResponse({ id: "trace-1" });

    await createMockRunGraph();
    await getRunGraph("run-1");
    await listTraceBundles();
    await captureTraceBundle("run-1");
    await getTraceBundle("bundle-1");
    await createTraceReplay("bundle-1", { config: { mode: "deterministic" } });
    await createEvalCapture("bundle-1", { capture_type: "regression" });

    expectCall(fetchMock, 1, "/api/admin/runs/graph/mock", { method: "POST" });
    expectCall(fetchMock, 2, "/api/admin/runs/run-1/graph", { cache: "no-store" });
    expectCall(fetchMock, 3, "/api/admin/runs/trace-bundles", { cache: "no-store" });
    expectCall(fetchMock, 4, "/api/admin/runs/run-1/trace-bundle", { method: "POST" });
    expectCall(fetchMock, 5, "/api/admin/runs/trace-bundles/bundle-1", {
      cache: "no-store"
    });
    expectCall(fetchMock, 6, "/api/admin/runs/trace-bundles/bundle-1/replays", {
      method: "POST"
    });
    expectCall(fetchMock, 7, "/api/admin/runs/trace-bundles/bundle-1/eval-captures", {
      method: "POST"
    });
  });
});
