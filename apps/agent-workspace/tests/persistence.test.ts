import { readFileSync } from "node:fs";
import { describe, expect, test } from "vitest";

const source = readFileSync(new URL("../app/page.tsx", import.meta.url), "utf8");

describe("agent workspace run persistence", () => {
  test("keeps selected run local storage and restore behavior", () => {
    expect(source).toContain("SELECTED_RUN_STORAGE_KEY");
    expect(source).toContain("window.localStorage.getItem");
    expect(source).toContain("window.localStorage.setItem");
    expect(source).toContain("restoreSelection");
  });
});
