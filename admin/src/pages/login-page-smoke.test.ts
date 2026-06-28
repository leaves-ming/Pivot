import { readFileSync } from "node:fs";
import { describe, expect, test } from "vitest";

describe("login page smoke", () => {
  test("keeps GitHub login and disconnect controls wired", () => {
    const source = readFileSync(new URL("../../app/login/page.tsx", import.meta.url), "utf8");

    expect(source).toContain("GitHub");
    expect(source).toContain("/api/auth/github");
    expect(source).toContain("NEXT_PUBLIC_API_BASE_URL");
  });
});
