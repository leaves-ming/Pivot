import { readFileSync } from "node:fs";
import { describe, expect, test } from "vitest";

describe("TablePanel source contract", () => {
  test("keeps title, count, wide state, and children rendering", () => {
    const source = readFileSync(new URL("./table-panel.tsx", import.meta.url), "utf8");

    expect(source).toContain("table-panel");
    expect(source).toContain("wide");
    expect(source).toContain("count !== undefined");
    expect(source).toContain("{children}");
  });
});
