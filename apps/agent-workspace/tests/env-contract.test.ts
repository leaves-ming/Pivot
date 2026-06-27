import { readFileSync } from "node:fs";
import { describe, expect, test } from "vitest";

const source = readFileSync(new URL("../app/api-client.ts", import.meta.url), "utf8");

describe("agent workspace env contract", () => {
  test("uses the standard API base URL and tenant headers", () => {
    expect(source).toContain("NEXT_PUBLIC_API_BASE_URL");
    expect(source).toContain('"x-pivot-tenant-id": TENANT_ID');
    expect(source).toContain('"x-pivot-user-id": USER_ID');
    expect(source).toContain('"x-pivot-role-codes": "customer_admin"');
  });
});
