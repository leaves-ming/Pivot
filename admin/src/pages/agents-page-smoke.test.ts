import { readFileSync } from "node:fs";
import { describe, expect, test } from "vitest";

describe("agents page smoke", () => {
  test("routes through the shared module page", () => {
    const source = readFileSync(new URL("../../app/agents/page.tsx", import.meta.url), "utf8");

    expect(source).toContain("ModulePage");
    expect(source).toContain('moduleId="agents"');
  });
});
