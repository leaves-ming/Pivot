import { readFileSync } from "node:fs";
import { describe, expect, test } from "vitest";

const source = readFileSync(new URL("../app/api-client.ts", import.meta.url), "utf8");

describe("training env contract", () => {
  test("uses the standard API base URL with compatibility fallbacks", () => {
    expect(source).toContain("NEXT_PUBLIC_API_BASE_URL");
    expect(source).toContain("NEXT_PUBLIC_PIVOT_BACKEND_URL");
    expect(source).toContain("NEXT_PUBLIC_PIVOT_API_URL");
    expect(source).toContain('headers.set("x-pivot-role-codes", roleCodes)');
  });
});
