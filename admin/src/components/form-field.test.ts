import { readFileSync } from "node:fs";
import { describe, expect, test } from "vitest";

describe("FormField source contract", () => {
  test("keeps label, compact state, and child control rendering", () => {
    const source = readFileSync(new URL("./form-field.tsx", import.meta.url), "utf8");

    expect(source).toContain("compact-field");
    expect(source).toContain("<span>{label}</span>");
    expect(source).toContain("{children}");
  });
});
