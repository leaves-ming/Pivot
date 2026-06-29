import { afterEach, describe, test, vi } from "vitest";
import {
  createTool,
  executeRegisteredTool,
  listToolCalls,
  listTools,
  setToolEnabled,
  updateTool
} from "./tools";
import { expectCall, stubApiResponse } from "./test-support";

describe("tools api client", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  test("uses registry, calls, enable, and execute routes", async () => {
    const fetchMock = stubApiResponse([]);
    const toolRequest = {
      code: "demo_tool",
      name: "Demo Tool",
      description: "Demo tool",
      tool_type: "function",
      input_schema: {},
      output_schema: {},
      permission_code: "ai:tools:manage",
      risk_level: "low",
      approval_policy: {},
      timeout_seconds: 10,
      metadata: {},
      enabled: true
    };

    await listTools();
    await listToolCalls();
    await createTool(toolRequest);
    await updateTool("tool-1", toolRequest);
    await setToolEnabled("tool-1", { enabled: true });
    await executeRegisteredTool("tool-1", {
      input: { query: "policy" },
      approved_by: null,
      metadata: {}
    });

    expectCall(fetchMock, 1, "/api/admin/tools");
    expectCall(fetchMock, 2, "/api/admin/tools/calls");
    expectCall(fetchMock, 3, "/api/admin/tools", { method: "POST" });
    expectCall(fetchMock, 4, "/api/admin/tools/tool-1", { method: "PATCH" });
    expectCall(fetchMock, 5, "/api/admin/tools/tool-1/enable", { method: "POST" });
    expectCall(fetchMock, 6, "/api/admin/tools/tool-1/execute", { method: "POST" });
  });
});
