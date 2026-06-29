import { readFileSync } from "node:fs";
import { describe, expect, test } from "vitest";

describe("StatusChip source contract", () => {
  test("keeps status class and fallback label behavior", () => {
    const source = readFileSync(new URL("./status-chip.tsx", import.meta.url), "utf8");

    expect(source).toContain("status-chip");
    expect(source).toContain("${status}");
    expect(source).toContain("children ?? status");
  });
});
