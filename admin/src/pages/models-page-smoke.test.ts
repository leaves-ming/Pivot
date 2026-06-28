import { readFileSync } from "node:fs";
import { describe, expect, test } from "vitest";

describe("models page smoke", () => {
  test("routes through the shared module page", () => {
    const source = readFileSync(new URL("../../app/models/page.tsx", import.meta.url), "utf8");

    expect(source).toContain("ModulePage");
    expect(source).toContain('moduleId="models"');
  });
});
