import { readFileSync } from "node:fs";
import { describe, expect, test } from "vitest";

describe("apps page smoke", () => {
  test("keeps app delivery and release controls wired", () => {
    const source = readFileSync(new URL("../../app/apps/page.tsx", import.meta.url), "utf8");

    expect(source).toContain("Apps");
    expect(source).toContain("/api/admin/apps");
    expect(source).toContain("NEXT_PUBLIC_API_BASE_URL");
  });
});
