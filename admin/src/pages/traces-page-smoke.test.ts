import { readFileSync } from "node:fs";
import { describe, expect, test } from "vitest";

describe("traces page smoke", () => {
  test("keeps run list and detail trace controls wired", () => {
    const source = readFileSync(new URL("../../app/traces/page.tsx", import.meta.url), "utf8");

    expect(source).toContain("Agent Traces");
    expect(source).toContain("listAgentRuns");
    expect(source).toContain("getAgentRun");
    expect(source).toContain("eventCounts");
  });
});
