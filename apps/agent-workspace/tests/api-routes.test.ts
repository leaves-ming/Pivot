import { readFileSync } from "node:fs";
import { describe, expect, test } from "vitest";

const clientSource = readFileSync(new URL("../app/api-client.ts", import.meta.url), "utf8");
const pageSource = readFileSync(new URL("../app/page.tsx", import.meta.url), "utf8");

describe("agent workspace api routes", () => {
  test("keeps typed list, detail, create, resume, and cancel routes wired", () => {
    expect(clientSource).toContain('apiRequest<AgentRunSummary[]>("/api/agent/runs")');
    expect(clientSource).toContain("/api/agent/runs/${agentRunId}");
    expect(clientSource).toContain('apiRequest<CreateAgentRunResponse>("/api/agent/runs"');
    expect(clientSource).toContain("/api/admin/agents/runs/${agentRunId}/resume");
    expect(clientSource).toContain("/api/admin/agents/runs/${agentRunId}/cancel");
  });

  test("keeps raw fetch out of the workspace page", () => {
    expect(pageSource).toContain("listAgentRuns");
    expect(pageSource).not.toContain("fetch(");
  });
});
