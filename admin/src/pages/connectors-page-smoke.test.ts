import { readFileSync } from "node:fs";
import { describe, expect, test } from "vitest";

describe("connectors page smoke", () => {
  test("keeps connector health and credentials controls wired", () => {
    const source = readFileSync(new URL("../../app/connectors/page.tsx", import.meta.url), "utf8");

    expect(source).toContain("Connectors");
    expect(source).toContain("/api/admin/connectors");
    expect(source).toContain("NEXT_PUBLIC_API_BASE_URL");
  });
});
