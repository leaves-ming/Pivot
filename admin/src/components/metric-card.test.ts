import { readFileSync } from "node:fs";
import { describe, expect, test } from "vitest";

describe("MetricCard source contract", () => {
  test("keeps tone, label, and value rendering", () => {
    const source = readFileSync(new URL("./metric-card.tsx", import.meta.url), "utf8");

    expect(source).toContain("metric-card");
    expect(source).toContain("tone = \"neutral\"");
    expect(source).toContain("<strong>{value}</strong>");
  });
});
