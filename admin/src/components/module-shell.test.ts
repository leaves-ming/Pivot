import { readFileSync } from "node:fs";
import { describe, expect, test } from "vitest";

describe("ModuleShell source contract", () => {
  test("keeps navigation, permission gate, and grouped module sections", () => {
    const source = readFileSync(new URL("./module-shell.tsx", import.meta.url), "utf8");

    expect(source).toContain("Admin navigation");
    expect(source).toContain("Permission menu");
    expect(source).toContain("permissionMenu.map");
    expect(source).toContain("modules.reduce");
    expect(source).toContain("usePathname");
  });
});
