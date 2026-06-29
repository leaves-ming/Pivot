import { readFileSync } from "node:fs";
import { describe, expect, test } from "vitest";

describe("admin page smoke", () => {
  test("evals page keeps its core controls wired through the API client", () => {
    const source = readFileSync(new URL("../app/evals/page.tsx", import.meta.url), "utf8");

    expect(source).toContain("Eval System");
    expect(source).toContain("Save Dataset");
    expect(source).toContain("Save Case");
    expect(source).toContain("Metric Trend");
    expect(source).toContain("from \"../../src/api/evals\"");
  });

  test("delivery page keeps its core controls wired through the API client", () => {
    const source = readFileSync(new URL("../app/delivery/page.tsx", import.meta.url), "utf8");

    expect(source).toContain("Customer Delivery");
    expect(source).toContain("Template");
    expect(source).toContain("Dry-run");
    expect(source).toContain("Run Smoke");
    expect(source).toContain("from \"../../src/api/delivery\"");
  });

  test("production page renders readiness, runtime lease, soak, and rollout data from API clients", () => {
    const source = readFileSync(new URL("../app/production/page.tsx", import.meta.url), "utf8");

    expect(source).toContain("Production Readiness");
    expect(source).toContain("Runtime Queue");
    expect(source).toContain("Soak Run");
    expect(source).toContain("Runtime Leases");
    expect(source).toContain("Rollout Policies");
    expect(source).toContain("from \"../../src/api/production\"");
    expect(source).toContain("from \"../../src/api/agents\"");
  });
});
