import { readFileSync } from "node:fs";
import { describe, expect, test } from "vitest";

const pageSource = readFileSync(new URL("../app/page.tsx", import.meta.url), "utf8");
const clientSource = readFileSync(new URL("../app/api-client.ts", import.meta.url), "utf8");
const eventSource = readFileSync(new URL("../app/agent-events.ts", import.meta.url), "utf8");

describe("agent workspace event stream", () => {
  test("keeps timeline, trace events, observation output, and final answer", () => {
    expect(clientSource).toContain("AgentTraceEvent");
    expect(pageSource).toContain("detail?.trace.map");
    expect(pageSource).toContain("latestObservationOutput");
    expect(eventSource).toContain("agent.observation");
    expect(eventSource).toContain("repoSearchHits");
    expect(eventSource).toContain("adminTraceHref");
    expect(pageSource).toContain("Final Answer");
  });
});
