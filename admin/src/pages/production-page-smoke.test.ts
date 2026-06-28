import { readFileSync } from "node:fs";
import { describe, expect, test } from "vitest";

describe("production page smoke", () => {
  test("keeps readiness, config, lease, soak, and rollout sections wired", () => {
    const source = readFileSync(new URL("../../app/production/page.tsx", import.meta.url), "utf8");

    expect(source).toContain("Production Readiness");
    expect(source).toContain("getProductionReadiness");
    expect(source).toContain("getProductionConfigExport");
    expect(source).toContain("Runtime Queue");
    expect(source).toContain("agent_worker_runtime");
    expect(source).toContain("queue_runtime");
    expect(source).toContain("Soak Run");
    expect(source).toContain("listProviderCallLeases");
    expect(source).toContain("Rollout Policies");
  });
});
