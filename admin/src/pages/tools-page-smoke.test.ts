import { readFileSync } from "node:fs";
import { describe, expect, test } from "vitest";

describe("tools page smoke", () => {
  test("keeps registry, enable, execute, and call history controls wired", () => {
    const source = readFileSync(new URL("../../app/tools/page.tsx", import.meta.url), "utf8");

    expect(source).toContain("Tool Registry");
    expect(source).toContain("createTool");
    expect(source).toContain("setToolEnabled");
    expect(source).toContain("executeRegisteredTool");
    expect(source).toContain("listToolCalls");
  });
});
