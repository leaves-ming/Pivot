import { readFileSync } from "node:fs";
import { describe, expect, test } from "vitest";

describe("media page smoke", () => {
  test("keeps image generation and media job controls wired", () => {
    const source = readFileSync(new URL("../../app/media/page.tsx", import.meta.url), "utf8");

    expect(source).toContain("Media");
    expect(source).toContain("/api/admin/media");
    expect(source).toContain("NEXT_PUBLIC_API_BASE_URL");
  });
});
