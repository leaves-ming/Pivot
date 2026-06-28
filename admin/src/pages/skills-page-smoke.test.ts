import { readFileSync } from "node:fs";
import { describe, expect, test } from "vitest";

describe("skills page smoke", () => {
  test("keeps skill manifest controls wired", () => {
    const source = readFileSync(new URL("../../app/skills/page.tsx", import.meta.url), "utf8");

    expect(source).toContain("Skills");
    expect(source).toContain("/api/admin/skills");
    expect(source).toContain("NEXT_PUBLIC_API_BASE_URL");
  });
});
