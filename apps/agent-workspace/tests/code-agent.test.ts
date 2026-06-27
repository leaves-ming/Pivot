import { readFileSync } from "node:fs";
import { describe, expect, test } from "vitest";

const source = readFileSync(new URL("../app/page.tsx", import.meta.url), "utf8");

describe("agent workspace code mode", () => {
  test("keeps read-only GitHub search and file read workflow", () => {
    expect(source).toContain("Code Agent");
    expect(source).toContain("github_repo_search");
    expect(source).toContain("github_read_file");
    expect(source).toContain("Read-only");
    expect(source).toContain("repoSearchHits");
    expect(source).toContain("readFilePreview");
  });
});
